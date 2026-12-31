//! Anonymous reads use a separate catalogue and media root. No guest token and no
//! fallback to authenticated handlers. Price, tags and creator IDs grant nothing.
use super::*;
use rusqlite::OpenFlags;
type Params = HashMap<String, String>;

fn edition() -> Result<PathBuf, ErrR> {
    let parent = base().join("open");
    let root = parent.join("current").canonicalize().map_err(|_| GONE)?;
    if root.parent() != Some(parent.as_path())
        || !root
            .file_name()
            .unwrap_or_default()
            .to_string_lossy()
            .starts_with("edition-")
    {
        return Err(GONE);
    }
    Ok(root)
}
// Project only deliberate owner changes onto reviewed public items. Neither
// private filenames nor a private cover are used as defaults here.
fn public_groups(c: &Connection, live: &Connection) -> anyhow::Result<()> {
    let mut edits = live.prepare(
        "select e.id,e.fid,e.member,e.family,e.position,e.custom_title,e.custom_label
        from variation_edits e join items i on i.id=e.id and i.fid=e.fid and i.member=e.member",
    )?;
    let mut rows = edits.query([])?;
    let mut started = false;
    let mut include = c.prepare(
        "select 1 from main.items i join available a on a.fid=i.fid
        where i.id=? and i.fid=? and i.member=?",
    )?;
    while let Some(row) = rows.next()? {
        let id: i64 = row.get(0)?;
        if !include.exists(rusqlite::params![
            id,
            row.get::<_, i64>(1)?,
            row.get::<_, i64>(2)?
        ])? {
            continue;
        }
        if !started {
            c.execute_batch("create temp table selected(id integer primary key,family text,position int,title text,label text);")?;
            started = true;
        }
        c.execute(
            "insert into selected values(?,?,?,?,?)",
            rusqlite::params![
                id,
                row.get::<_, String>(3)?,
                row.get::<_, i64>(4)?,
                row.get::<_, Option<String>>(5)?,
                row.get::<_, Option<String>>(6)?
            ],
        )?;
    }
    if started {
        c.execute_batch("create temp table mapsets(id integer primary key,family text,title text,label text,position integer);
            insert into temp.mapsets select * from main.mapsets where id not in (select id from selected);
            insert into temp.mapsets
            select s.id,s.family,coalesce(s.title,first_value(coalesce(m.title,i.title)) over (partition by s.family order by s.position)),
            coalesce(s.label,m.label,i.title),s.position
            from selected s join main.items i on i.id=s.id left join main.mapsets m on m.id=s.id where s.family!='';
            create index temp.edited_families on mapsets(family,position);")?;
    }
    Ok(())
}
// Cache parsing only. A withdrawal or a broken ledger must take effect even
// when the file size and timestamp have not changed.
type Grants = Arc<HashMap<String, V>>;
fn approvals() -> anyhow::Result<Grants> {
    static LEDGER: Mutex<Option<(Vec<u8>, Grants)>> = Mutex::new(None);
    let mut cache = LEDGER.lock().unwrap_or_else(|e| e.into_inner());
    let bytes = fs::read("licenses/reviewed.json")?;
    if let Some((prior, grants)) = cache.as_ref() {
        if *prior == bytes {
            return Ok(grants.clone());
        }
    }
    let entries: Vec<V> = serde_json::from_slice(&bytes)?;
    let grants: Grants = Arc::new(
        entries
            .into_iter()
            .filter_map(|g| Some((g["sha256"].as_str()?.to_owned(), g)))
            .collect(),
    );
    *cache = Some((bytes, grants.clone()));
    Ok(grants)
}

fn public_db(root: &std::path::Path, asset: Option<i64>) -> anyhow::Result<Connection> {
    let c = Connection::open_with_flags(
        root.join(".atlas/data/atlas.db"),
        OpenFlags::SQLITE_OPEN_READ_ONLY,
    )?;
    let approved = approvals()?;
    let live = Connection::open_with_flags(
        base().join("data/atlas.db"),
        OpenFlags::SQLITE_OPEN_READ_ONLY,
    )?;
    live.busy_timeout(Duration::from_secs(3))?;
    let mut check = live.prepare("select 1 from files where id=? and hash=? and state='live'")?;
    c.execute_batch(
        "pragma temp_store=memory;create temp table available(fid integer primary key);",
    )?;
    {
        // A single download needs just its parent grant. Listings and bundles
        // still evaluate the entire catalogue against the live library.
        let mut rows = c.prepare(if asset.is_some() {
            "select f.id,f.hash,g.approval from main.files f join main.grants g on g.fid=f.id
             where f.id=(select fid from main.items where id=?1)"
        } else {
            "select f.id,f.hash,g.approval from main.files f join main.grants g on g.fid=f.id where ?1 is null"
        })?;
        let mut add = c.prepare("insert into available values(?)")?;
        let mut rows = rows.query([asset])?;
        while let Some(row) = rows.next()? {
            let fid: i64 = row.get(0)?;
            let sha: String = row.get(1)?;
            let grant: V = serde_json::from_str(&row.get::<_, String>(2)?)?;
            if approved.get(sha.as_str()) == Some(&grant)
                && check.exists(rusqlite::params![fid, sha])?
            {
                add.execute([fid])?;
            }
        }
    }
    if asset.is_none() {
        public_groups(&c, &live)?;
    }
    c.execute_batch("create temp view files as select f.id,path,hash,bytes,mtime,case when a.fid is null then 'withdrawn' else f.state end as state,issue from main.files f left join available a on a.fid=f.id;
 create temp view offers as select * from main.offers where id in(select offer from main.sources join available using(fid));
 pragma query_only=on;")?;
    Ok(c)
}
fn allowed(c: &Connection, id: i64) -> anyhow::Result<bool> {
    Ok(
        c.prepare("select 1 from items join available using(fid) where id=?")?
            .exists([id])?,
    )
}
async fn read(Path(op): Path<String>, Query(q): Query<Params>) -> Reply {
    if !matches!(
        op.as_str(),
        "find" | "item" | "pages" | "catalog" | "collections" | "folders"
    ) {
        return Err(GONE);
    }
    let root = edition()?;
    let v = tokio::task::spawn_blocking(move || -> anyhow::Result<V> {
        let c = public_db(&root, None)?;
        if matches!(op.as_str(), "item" | "pages")
            && !allowed(&c, q.get("id").and_then(|s| s.parse().ok()).unwrap_or(0))?
        {
            return Ok(V::Null);
        }
        api::query(&c, &op, &q, false)
    })
    .await
    .map_err(err)?
    .map_err(err)?;
    if v.is_null() {
        return Err(GONE);
    }
    ok(v)
}
type Asset = (PathBuf, String, String, String);
fn lookup(dir: &std::path::Path, mode: &str, id: i64, n: u32) -> anyhow::Result<Option<Asset>> {
    // Bound concurrent database open/close churn in galleries. This guard
    // runs on the blocking pool and never covers file streaming or rendering.
    static LOOKUP: Mutex<()> = Mutex::new(());
    let _guard = LOOKUP.lock().unwrap_or_else(|e| e.into_inner());
    let c = public_db(dir, Some(id))?;
    let row = c
        .query_row(
            "select f.path,f.hash,i.member,i.ext,i.name,json_extract(i.attr,'$.terms')
       from items i join files f on i.fid=f.id where i.id=? and f.state='live'",
            [id],
            |r| {
                Ok((
                    r.get::<_, String>(0)?,
                    r.get::<_, String>(1)?,
                    r.get::<_, i64>(2)?,
                    r.get::<_, String>(3)?,
                    r.get::<_, String>(4)?,
                    r.get::<_, String>(5)?,
                ))
            },
        )
        .optional()?;
    let Some((path, h, m, e, name, terms)) = row else {
        return Ok(None);
    };
    let cache = dir.join(".atlas/cache");
    let key = format!("{h}_{m}");
    let file = match mode {
        "file" | "media"
            if mode == "file" || matches!(e.as_str(), "jpg" | "png" | "jpeg" | "webp") =>
        {
            if m < 0 {
                dir.join(path)
            } else {
                cache.join(format!("{key}.{e}"))
            }
        }
        "thumb" | "preview" if n == 1 || e == "pdf" => cache.join(format!("{key}_{mode}{n}.webp")),
        "page" if e == "pdf" => cache.join(format!("{key}_page{n}.webp")),
        "document" if matches!(e.as_str(), "pdf" | "txt" | "md") => {
            cache.join(format!("{key}_doc.json"))
        }
        "scene" if e == "dd2vtt" && n == 1 => cache.join(format!("{key}_scene1.json")),
        "tile" if matches!(e.as_str(), "png" | "jpg" | "jpeg" | "webp") => {
            let d = cache.join(format!("{key}_tiles"));
            if n == 1 {
                d.join("size.json")
            } else {
                d.join(format!(
                    "map_files/0/{}_{}.webp",
                    (n - 2) % 128,
                    (n - 2) / 128
                ))
            }
        }
        _ => return Ok(None),
    };
    Ok(Some((file, name, e, terms)))
}
async fn asset(
    State(a): State<App>,
    Path((kind, id)): Path<(String, i64)>,
    Query(p): Query<Params>,
    r: Request,
) -> Reply {
    if !matches!(
        kind.as_str(),
        "thumb" | "file" | "media" | "page" | "preview" | "document" | "scene" | "tile"
    ) {
        return Err(GONE);
    }
    let n = p
        .get("page")
        .and_then(|s| s.parse::<u32>().ok())
        .unwrap_or(1)
        .clamp(1, 20000);
    let root = edition()?;
    let dir = root.clone();
    let mode = kind.clone();
    let (mut file, name, _ext, terms) =
        tokio::task::spawn_blocking(move || lookup(&dir, &mode, id, n))
            .await
            .map_err(err)?
            .map_err(err)?
            .ok_or(GONE)?;
    if !file.is_file() {
        let _permit = tokio::time::timeout(Duration::from_secs(12), a.guests.acquire())
            .await
            .map_err(|_| BUSY)?
            .map_err(err)?;
        if !file.is_file() {
            let data = api::worker_at(
                "media",
                &[kind.clone(), id.to_string(), n.to_string()],
                None,
                root.join(".atlas"),
            )
            .await?;
            let v: V = serde_json::from_slice(&data).map_err(err)?;
            file = PathBuf::from(v["path"].as_str().ok_or(GONE)?);
        }
    }
    if !file.starts_with(&root) || file.canonicalize().ok().as_ref() != Some(&file) {
        return Err(GONE);
    }
    let mut res = serve(file, r, kind == "file").await?;
    res.headers_mut().insert(
        header::LINK,
        format!("<{terms}>; rel=\"license\"").parse().map_err(err)?,
    );
    if kind == "file" {
        let safe = std::path::Path::new(&name)
            .file_name()
            .and_then(|s| s.to_str())
            .ok_or(GONE)?;
        let enc = safe
            .bytes()
            .map(|b| format!("%{b:02X}"))
            .collect::<String>();
        res.headers_mut().insert(
            header::CONTENT_DISPOSITION,
            format!("attachment; filename*=UTF-8''{enc}")
                .parse()
                .map_err(err)?,
        );
    }
    if kind == "document" {
        res.headers_mut()
            .insert(header::CONTENT_TYPE, "application/json".parse().unwrap());
    }
    Ok(res)
}
async fn bundle(State(a): State<App>, Json(ids): Json<Vec<i64>>) -> Reply {
    let root = edition()?;
    if ids.is_empty() || ids.len() > 200 {
        return Err(BAD);
    }
    let dir = root.clone();
    let body = tokio::task::spawn_blocking(move || -> anyhow::Result<Option<Vec<u8>>> {
        let c = public_db(&dir, None)?;
        let mut seen = std::collections::HashSet::new();
        let mut size = 0i64;
        for &id in &ids {
            if !seen.insert(id) || !allowed(&c, id)? {
                return Ok(None);
            }
            size += c.query_row("select size from items where id=?", [id], |r| {
                r.get::<_, i64>(0)
            })?;
        }
        if size > 1 << 30 {
            return Ok(None);
        }
        Ok(Some(json!(ids).to_string().into_bytes()))
    })
    .await
    .map_err(err)?
    .map_err(err)?
    .ok_or(GONE)?;
    let _permit = a.guests.try_acquire().map_err(|_| BUSY)?;
    let data = api::worker_at(
        "media",
        &["public-bundle".into()],
        Some(body),
        root.join(".atlas"),
    )
    .await?;
    let v: V = serde_json::from_slice(&data).map_err(err)?;
    let path = PathBuf::from(v["path"].as_str().ok_or(GONE)?);
    if path.parent() != Some(root.join(".atlas/cache").as_path())
        || path.canonicalize().ok().as_ref() != Some(&path)
    {
        return Err(GONE);
    }
    let out = serve(path.clone(), Request::new(Body::empty()), true).await;
    let _ = fs::remove_file(path);
    out
}
pub fn routes() -> Router<App> {
    Router::new()
        .route("/read/{name}", get(read))
        .route("/asset/{kind}/{id}", get(asset))
        .route("/bundle", post(bundle).layer(DefaultBodyLimit::max(4096)))
}
