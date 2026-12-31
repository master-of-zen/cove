use super::*;
use rusqlite::params_from_iter;
type Params = HashMap<String, String>;
fn text<'a>(p: &'a Params, k: &str) -> &'a str {
    p.get(k).map(String::as_str).unwrap_or_default()
}
fn num(p: &Params, k: &str) -> i64 {
    text(p, k).parse::<i64>().unwrap_or_default().max(0)
}
fn list(c: &Connection, sql: &str, args: &[String]) -> anyhow::Result<Vec<V>> {
    let mut stmt = c.prepare(sql)?;
    let names: Vec<_> = stmt.column_names().iter().map(|n| n.to_string()).collect();
    let mut out = Vec::new();
    let mut rows = stmt.query(params_from_iter(args))?;
    while let Some(r) = rows.next()? {
        let mut v = json!({});
        for (i, n) in names.iter().enumerate() {
            use rusqlite::types::ValueRef::*;
            v[n] = match r.get_ref(i)? {
                Null => V::Null,
                Integer(n) => n.into(),
                Real(n) => n.into(),
                Text(t) => {
                    let s = String::from_utf8_lossy(t);
                    if ["info", "edited", "attr", "history", "detail"].contains(&n.as_str()) {
                        serde_json::from_str(&s).unwrap_or(V::Null)
                    } else {
                        json!(s)
                    }
                }
                _ => V::Null,
            };
        }
        out.push(v)
    }
    Ok(out)
}
// Posts use the first matching rendition. Other members are available
// in the viewer even if they do not match the current filter (e.g. grid).
fn group_posts(p: &Params) -> bool {
    matches!(text(p, "mode"), "mapsets" | "variants")
        && text(p, "variant").is_empty()
        && text(p, "group").is_empty()
}

fn variations(c: &Connection, id: i64) -> anyhow::Result<Vec<V>> {
    list(
        c,
        &format!(
            "select i.id,i.ext,i.size,i.title,i.kind,i.who,i.pack,m.label,m.title post,m.family
        from mapsets m join items i on i.id=m.id join files f on f.id=i.fid
        where f.state='live'
        and m.family=(select family from mapsets where id={id}) order by m.position"
        ),
        &[],
    )
}

// Discover still lists publisher packs. Only standalone map listings with
// exactly one active item may be folded into one map post.
const DISCOVER_SETS: &str = "offers o left join (
    select i.offer, m.family, m.position, i.id cover from mapsets m
    join items i on i.id=m.id join files f on f.id=i.fid
    where f.state='live' and i.member=-1
    and not exists (select 1 from items j join files g on j.fid=g.id
        where j.offer=i.offer and j.id!=i.id and g.state='live')
    and json_extract((select info from offers where id=i.offer),'$.channel')='Publisher'
) render on render.offer=o.id";

// Compute type counts in the same edition and search scope as the results.
// Only the type selection is omitted so visitors can switch type in one click.
fn map_filter(
    c: &Connection,
    p: &Params,
    discover: bool,
    clause: &mut String,
    args: &mut Vec<String>,
    group: &str,
) -> anyhow::Result<V> {
    if num(p, "maps") != 1
        && ["maptype", "terrain", "grid"]
            .iter()
            .all(|k| text(p, k).is_empty())
    {
        return Ok(V::Null);
    }
    let (table, alias, source) = if discover {
        ("mapoffer", "o", "offers")
    } else {
        ("mapitem", "i", "items")
    };
    clause.push_str(&format!(" and {alias}.id in (select id from {table})"));
    for field in ["terrain", "grid"] {
        if !text(p, field).is_empty() {
            clause.push_str(&format!(" and {alias}.id in (select m.id from {table} m,json_each(m.labels) j where j.value=?)"));
            args.push(text(p, field).to_string());
        }
    }
    let counts = if discover && group_posts(p) {
        list(
            c,
            &format!(
                "select j.value tag,count(distinct coalesce(render.family,o.id)) n from {DISCOVER_SETS} join mapoffer m on m.id=o.id,json_each(m.labels) j where {clause} group by j.value"
            ),
            args,
        )?
    } else if !discover && group_posts(p) {
        list(
            c,
            &format!(
                "select j.value tag,count(distinct coalesce(s.family,i.id)) n from items i join mapitem m on m.id=i.id left join mapsets s on s.id=i.id, json_each(m.labels) j where {clause} group by j.value"
            ),
            args,
        )?
    } else {
        list(
            c,
            &format!(
                "select j.value tag,count(*) n from (select {alias}.id from {source} {alias} where {clause}{group}) hits join {table} m on hits.id=m.id, json_each(m.labels) j group by j.value"
            ),
            args,
        )?
    };
    if !text(p, "maptype").is_empty() {
        clause.push_str(&format!(
            " and {alias}.id in (select m.id from {table} m,json_each(m.labels) j where j.value=?)"
        ));
        args.push(text(p, "maptype").to_string());
    }
    Ok(json!(counts))
}
fn search(c: &Connection, p: &Params) -> anyhow::Result<V> {
    let mut args: Vec<String> = vec![];
    let mut cond = vec!["i.fid not in (select id from files where state!='live')".to_string()];
    let q = text(p, "q").trim();
    let limit = if num(p, "limit") == 0 {
        42
    } else {
        num(p, "limit").min(200)
    };
    let offset = num(p, "offset").min(10000000);
    if text(p, "scope") == "discover" {
        let mut sql = String::from("1");
        if !text(p, "licence").is_empty() {
            sql.push_str(" and json_extract(info,'$.keep')=?");
            args.push(text(p, "licence").to_owned());
        }
        for w in q.split_whitespace().take(10) {
            sql.push_str(" and lower(info) like ?");
            args.push(format!("%{}%", w.to_lowercase()))
        }
        for k in [
            "creator", "category", "system", "language", "genre", "channel",
        ] {
            if !text(p, k).is_empty() {
                sql.push_str(&format!(
                    " and instr(lower(json_extract(info,'$.{k}')), lower(?))>0"
                ));
                args.push(text(p, k).to_owned());
            }
        }
        if let Ok(n) = text(p, "maxPrice").parse::<f64>() {
            if n.is_finite() && n >= 0. {
                sql.push_str(&format!(" and json_extract(info,'$.price')<={n}"))
            }
        }
        match text(p, "cost") {
            "free" => sql.push_str(" and json_extract(info,'$.price')=0"),
            "paid" => sql.push_str(" and json_extract(info,'$.price')>0"),
            "unknown" => sql.push_str(" and json_extract(info,'$.price') is null"),
            _ => {}
        }
        let cnt = "(select count(distinct s.fid) from sources s join files f on f.id=s.fid where s.offer=o.id and f.state='live')";
        if let Some(op) = match text(p, "owned") {
            "saved" => Some(">0"),
            "missing" => Some("=0"),
            _ => None,
        } {
            sql.push_str(&format!(" and {cnt}{op}"))
        }
        let facets = map_filter(c, p, true, &mut sql, &mut args, "")?;
        if group_posts(p) {
            let from =
                format!("from {DISCOVER_SETS} where {sql} group by coalesce(render.family,o.id)");
            let total: i64 = c.query_row(
                &format!("select count(*) from (select 1 {from})"),
                params_from_iter(&args),
                |r| r.get(0),
            )?;
            let mut rows = list(
                c,
                &format!(
                    "select info,{cnt} saved,render.cover mapId,min(render.position) priority {from} order by saved desc,creator collate nocase,o.id limit {limit} offset {offset}"
                ),
                &args,
            )?;
            for row in &mut rows {
                if let Some(id) = row["mapId"].as_i64() {
                    let set = variations(c, id)?;
                    if set.len() > 1 {
                        row["post"] = set[0]["post"].clone();
                        row["variationCount"] = json!(set.len());
                        row["info"]["cover"] = json!(id);
                    } else {
                        row["mapId"] = V::Null;
                    }
                }
            }
            return Ok(json!({"total":total,"items":rows,"facets":facets}));
        }
        let total: i64 = c.query_row(
            &format!("select count(*) from offers o where {sql}"),
            params_from_iter(&args),
            |r| r.get(0),
        )?;
        let rows = list(
            c,
            &format!(
                "select info,{cnt} saved from offers o where {sql} order by saved desc,creator collate nocase,o.id limit {limit} offset {offset}"
            ),
            &args,
        )?;
        return Ok(json!({"total":total,"items":rows,"facets":facets}));
    }
    let tokens = |s: &str| {
        s.split(|v: char| !v.is_alphanumeric())
            .filter(|t| !t.is_empty())
            .take(18)
            .map(|t| format!("\"{t}\"*"))
            .collect::<Vec<_>>()
    };
    if !text(p, "licence").is_empty() {
        cond.push("json_extract(i.attr,'$.licence')=?".into());
        args.push(text(p, "licence").to_owned());
    }
    let taxonomy = setting(c, "taxonomy")?;
    let mut clause: Vec<String> = vec![];
    for w in q.split_whitespace().take(16) {
        let mut variants = tokens(w);
        if let Some(aliases) = taxonomy["aliases"].as_object() {
            for (key, value) in aliases {
                if key.eq_ignore_ascii_case(w)
                    || value
                        .as_str()
                        .unwrap_or("")
                        .split(',')
                        .any(|a| a.trim().to_lowercase() == w.to_lowercase())
                {
                    variants.extend(tokens(key));
                    variants.extend(tokens(value.as_str().unwrap_or("")));
                }
            }
        }
        if !variants.is_empty() {
            clause.push(format!("({})", variants.join(" OR ")))
        }
    }
    let any = tokens(text(p, "any"));
    if !any.is_empty() {
        clause.push(format!("({})", any.join(" OR ")))
    }

    if !clause.is_empty() {
        cond.push("i.id in (select rowid from search where search match ? union select iid from pages where pages match ?)".into());
        args.extend([clause.join(" AND "), clause.join(" AND ")]);
    }
    let neg = tokens(text(p, "exclude"));
    if !neg.is_empty() {
        cond.push("i.id not in(select rowid from search where search match ?)".into());
        args.push(neg.join(" OR "))
    }
    for (k, col) in [
        ("kind", "i.kind"),
        ("ext", "i.ext"),
        ("creator", "i.who"),
        ("group", "i.grp"),
        ("variant", "i.variant"),
        ("pack", "i.pack"),
    ] {
        if !text(p, k).is_empty() {
            if k == "kind"
                && taxonomy["types"].as_array().is_some_and(|a| {
                    a.iter().any(|s| {
                        s.as_str()
                            .is_some_and(|x| x.starts_with(&format!("{}/", text(p, k))))
                    })
                })
            {
                cond.push("(i.kind=? or instr(i.kind,?||'/')=1)".into());
                args.push(text(p, k).to_owned());
            } else {
                cond.push(format!("{col}=?"));
            }
            args.push(text(p, k).to_owned())
        }
    }
    if !text(p, "offer").is_empty() {
        cond.push("i.fid in (select fid from sources where offer=?)".into());
        args.push(text(p, "offer").into())
    }
    for k in ["system", "language", "genre", "tags"].into_iter().chain(
        taxonomy["fields"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(V::as_str),
    ) {
        for term in text(p, k)
            .split(',')
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .take(10)
        {
            if matches!(k, "system" | "language" | "genre") {
                cond.push("((i.offer in (select o.id from offers o,json_each(o.info) j where j.key=? and instr(lower(j.value),lower(?))>0) and (i.edited='{}' or not exists(select 1 from json_each(i.edited) where key=?))) or (i.edited!='{}' and exists(select 1 from json_each(i.edited) where key=? and instr(lower(value),lower(?))>0)))".into());
                args.extend([k.into(), term.into(), k.into(), k.into(), term.into()]);
            } else {
                cond.push("i.edited!='{}' and exists(select 1 from json_each(i.edited) where key=? and instr(lower(value),lower(?))>0)".into());
                args.extend([k.into(), term.into()]);
            }
        }
    }
    for (k, op) in [("minMB", ">="), ("maxMB", "<=")] {
        if let Ok(n) = text(p, k).parse::<f64>() {
            if n.is_finite() {
                cond.push(format!("i.size{op}{}", (n * 1048576.) as i64))
            }
        }
    }
    if num(p, "fid") > 0 {
        cond.push(format!("i.fid={} and i.member>=0", num(p, "fid")))
    }
    if num(p, "originals") == 1 {
        cond.push("i.member=-1".into())
    }
    if !text(p, "folder").is_empty() {
        cond.push("i.fid in (select id from files where instr(path,?)=1)".into());
        args.push(text(p, "folder").to_owned())
    }
    let ids: Vec<_> = text(p, "ids")
        .split(',')
        .filter_map(|n| n.parse::<u64>().ok())
        .take(800)
        .map(|v| v.to_string())
        .collect();
    let mut order = if text(p, "sort") == "name" {
        "i.title collate nocase,i.id"
    } else if text(p, "sort") == "size" {
        "i.size desc,i.id"
    } else {
        "i.stamp desc,i.id"
    }
    .to_string();
    if p.contains_key("ids") {
        let keys = ids.join(",");
        cond.push(format!("i.id in ({keys})"));
        order = format!("instr(',{keys},',','||i.id||',')")
    }
    let group = match text(p, "mode") {
        "equivalent" => {
            " group by coalesce((select iid from checks where other=i.id and match=1 limit 1),i.id)"
        }
        _ => "",
    };
    let mut clause = cond.join(" and ");
    let facets = map_filter(c, p, false, &mut clause, &mut args, group)?;
    let posts = group_posts(p);
    // SQLite takes bare result columns from the row supplying the single
    // minimum. Rank within the filtered rows, including when the cover is hidden.
    let join = if posts {
        "items i left join mapsets v on v.id=i.id"
    } else {
        "items i"
    };
    let group = if posts {
        " group by coalesce(v.family,i.id)"
    } else {
        group
    };
    let from = format!("from {join} where {clause}{group}");
    let sql = if group.is_empty() {
        format!("select count(*) {from}")
    } else {
        format!("select count(*) from (select 1 {from})")
    };
    let total: i64 = c.query_row(&sql, params_from_iter(&args), |r| r.get(0))?;
    let columns = if posts {
        "1 as copies,min(coalesce(v.position,0)) priority"
    } else if group.is_empty() {
        "1 as copies"
    } else {
        "count(*) as copies"
    };
    let mut rows = list(
        c,
        &format!(
            "select i.id,i.title,i.name,i.kind,i.size,i.who,i.fid,i.member,i.ext,i.attr,i.edited,i.pack,i.grp,i.variant,i.offer,(select path from files where id=i.fid) path,{columns} {from} order by {order} limit {limit} offset {offset}"
        ),
        &args,
    )?;
    if posts {
        for row in &mut rows {
            let set = variations(c, row["id"].as_i64().unwrap())?;
            if set.len() > 1 {
                row["variationCount"] = json!(set.len());
                row["post"] = set[0]["post"].clone();
            }
        }
    }
    Ok(json!({"items":rows,"total":total,"facets":facets}))
}
pub(super) fn query(c: &Connection, name: &str, p: &Params, admin: bool) -> anyhow::Result<V> {
    match name {
        "find" => search(c, p),
        "pick" if admin => {
            let mut files = p.clone();
            files.insert("mode".into(), "files".into());
            files.remove("scope");
            let mut result = search(c, &files)?;
            for row in result["items"].as_array_mut().unwrap() {
                let set = variations(c, row["id"].as_i64().unwrap())?;
                if let Some(one) = set.iter().find(|v| v["id"] == row["id"]) {
                    row["family"] = one["family"].clone();
                    row["label"] = one["label"].clone();
                    if set.len() > 1 {
                        row["variationCount"] = json!(set.len());
                    }
                }
            }
            Ok(result)
        }
        "catalog" => Ok(
            json!({"kinds":list(c,"select kind,count(*) n from items i where i.fid not in(select id from files where state!='live') group by kind order by n desc",&[])?,"offers":list(c,"select count(*) n,count(distinct creator) people from offers",&[])?,"files":list(c,"select count(*) n,sum(bytes) bytes from files where state='live'",&[])?,"taxonomy":setting(c,"taxonomy")?,"preferences":if admin{setting(c,"preferences")?}else{V::Null},"admin":admin}),
        ),
        "item" => {
            let id = num(p, "id");
            let mut r=list(c,&format!("select i.*,f.path,f.hash,f.issue from items i join files f on i.fid=f.id where f.state='live' and i.id={id}"),&[])?.pop().unwrap_or(V::Null);
            if !r.is_null() {
                r.as_object_mut().unwrap().remove("words");
                let set = variations(c, id)?;
                if admin && !set.is_empty() {
                    r["family"] = set[0]["family"].clone();
                }
                if set.len() > 1 {
                    r["post"] = set[0]["post"].clone();
                    r["variations"] = json!(set);
                }
                if r["kind"]
                    .as_str()
                    .is_some_and(|x| x == "Maps" || x.starts_with("Maps/"))
                {
                    r["mapLabels"] = json!(list(
                        c,
                        &format!(
                            "select j.value tag from mapitem m,json_each(m.labels) j where m.id={id}"
                        ),
                        &[]
                    )?);
                }
                r["prediction"] = list(
                    c,
                    &format!("select label,score from vectors where iid={id}"),
                    &[],
                )?
                .pop()
                .unwrap_or(V::Null);
                r["learning"]=list(c,&format!("select attr from items where grp=(select grp from items where id={id}) and id!={id} and attr!='{{}}' limit 1"),&[])?.pop().unwrap_or(V::Null);
                r["offers"] = json!(list(
                    c,
                    &format!(
                        "select distinct o.info from offers o join sources s on o.id=s.offer join items i on i.fid=s.fid where i.id={id}"
                    ),
                    &[]
                )?);
            }
            Ok(r)
        }
        "pages" => {
            let id = num(p, "id");
            let mut out = list(
                c,
                &format!(
                    "select page,body from pages where iid={id} and page={}",
                    num(p, "page")
                ),
                &[],
            )?;
            let words = text(p, "q")
                .split_whitespace()
                .map(|v| format!("\"{}\"*", v.replace('"', "")))
                .take(8)
                .collect::<Vec<_>>();
            let hits = if words.is_empty() {
                vec![]
            } else {
                list(
                    c,
                    &format!("select page from pages where iid={id} and pages match ? limit 80"),
                    &[words.join(" AND ")],
                )?
            };
            Ok(json!({"text":out.pop(),"hits":hits}))
        }
        "folders" => Ok(json!(list(
            c,
            "select path,id from files where state='live' order by path",
            &[]
        )?)),
        "collections" => Ok(json!(list(
            c,
            "select pack,who,count(*) n from items i join files f on f.id=i.fid where f.state='live' group by who,pack order by pack",
            &[]
        )?)),
        "manage" if admin => Ok(
            json!({"jobs":list(c,"select * from jobs order by ts desc limit 50",&[])?,"trash":list(c,"select id,path,bytes from files where state='trash'",&[])?,"issues":list(c,"select path,issue,state from files where issue!='' or state='missing' limit 50",&[])?,"attempts":list(c,"select * from attempts order by ts desc limit 30",&[])?,"journal":list(c,"select id,ts,op from journal order by id desc limit 50",&[])?,"config":setting(c,"config")?,"decisions":setting(c,"decisions")?}),
        ),
        _ => anyhow::bail!("Unknown action"),
    }
}
fn setting(c: &Connection, k: &str) -> anyhow::Result<V> {
    let s: Option<String> = c
        .query_row("select v from settings where k=?", [k], |r| r.get(0))
        .optional()?;
    Ok(serde_json::from_str(s.as_deref().unwrap_or("null"))?)
}
async fn read(
    axum::Extension(admin): axum::Extension<bool>,
    Path(name): Path<String>,
    Query(q): Query<Params>,
) -> Reply {
    if matches!(name.as_str(), "manage" | "pick") && !admin {
        return Err(DENY);
    }
    let v = tokio::task::spawn_blocking(move || query(&*db()?, &name, &q, admin))
        .await
        .map_err(err)?
        .map_err(err)?;
    ok(v)
}
pub async fn worker(name: &str, args: &[String], input: Option<Vec<u8>>) -> Result<Vec<u8>, ErrR> {
    worker_at(name, args, input, base()).await
}
pub(super) async fn worker_at(
    name: &str,
    args: &[String],
    input: Option<Vec<u8>>,
    root: PathBuf,
) -> Result<Vec<u8>, ErrR> {
    use tokio::io::AsyncWriteExt;
    let mut cmd = tokio::process::Command::new(base().join("venv/bin/python"));
    cmd.env("B", root)
        .arg("-B")
        .arg(format!("worker/{name}.py"))
        .args(args)
        .kill_on_drop(true)
        .stdin(std::process::Stdio::piped())
        .stdout(std::process::Stdio::piped());
    let mut child = cmd.spawn().map_err(err)?;
    if let Some(data) = input {
        child
            .stdin
            .take()
            .unwrap()
            .write_all(&data)
            .await
            .map_err(err)?
    }
    let o = tokio::time::timeout(Duration::from_secs(110), child.wait_with_output())
        .await
        .map_err(err)?
        .map_err(err)?;
    if !o.status.success() {
        return Err(GONE);
    }
    Ok(o.stdout)
}
async fn asset(
    State(a): State<App>,
    Path((kind, id)): Path<(String, i64)>,
    Query(p): Query<Params>,
    r: Request,
) -> Reply {
    if !matches!(
        kind.as_str(),
        "file" | "thumb" | "preview" | "media" | "page" | "scene" | "wave" | "document" | "tile"
    ) {
        return Err(BAD);
    }
    if matches!(kind.as_str(), "thumb" | "preview" | "page" | "tile") {
        let mode = kind.clone();
        let n = num(&p, "page").clamp(1, 20000);
        let cached=tokio::task::spawn_blocking(move ||->anyhow::Result<Option<PathBuf>>{
            let c=db()?;
            let row=c.query_row("select f.hash,i.member from items i join files f on i.fid=f.id where f.state='live' and i.id=?",[id],|r|Ok((r.get::<_,String>(0)?,r.get::<_,i64>(1)?))).optional()?;
            if let Some((hash,member))=row{
                let cache=base().join("cache");
                let path=if mode=="tile" {
                    let dir=cache.join(format!("{hash}_{member}_tiles"));
                    if n==1{dir.join("size.json")}else{dir.join(format!("map_files/0/{}_{}.webp",(n-2)%128,(n-2)/128))}
                }else{cache.join(format!("{hash}_{member}_{mode}{n}.webp"))};
                if hash.len()==64 && hash.bytes().all(|x|x.is_ascii_hexdigit()) && path.is_file() && !path.is_symlink(){return Ok(Some(path))}
            }
            Ok(None)
        }).await.map_err(err)?.map_err(err)?;
        if let Some(path) = cached {
            return serve(path, r, false).await;
        }
    }
    let _permit = a.work.acquire().await.map_err(err)?;
    let data = worker(
        "media",
        &[
            kind.clone(),
            id.to_string(),
            num(&p, "page").min(20000).to_string(),
        ],
        None,
    )
    .await?;
    let value: V = serde_json::from_slice(&data).map_err(err)?;
    let file = PathBuf::from(value["path"].as_str().ok_or(GONE)?);
    if !file.starts_with(base().parent().unwrap()) || file.canonicalize().map_err(err)? != file {
        return Err(GONE);
    }
    let mut out = serve(file, r, kind == "file").await?;
    if kind == "file" {
        let name = value["name"].as_str().unwrap_or("download");
        let enc = name
            .bytes()
            .map(|b| format!("%{b:02X}"))
            .collect::<String>();
        out.headers_mut().insert(
            header::CONTENT_DISPOSITION,
            format!("attachment; filename*=UTF-8''{enc}")
                .parse()
                .map_err(err)?,
        );
    }
    Ok(out)
}
async fn picture(Path(name): Path<String>, r: Request) -> Reply {
    if name.len() != 20
        || !name.ends_with(".png")
        || !name.as_bytes()[..16].iter().all(u8::is_ascii_hexdigit)
    {
        return Err(GONE);
    }
    serve(
        base()
            .parent()
            .unwrap()
            .join("TTRPG/Wayfinder/previews")
            .join(name),
        r,
        false,
    )
    .await
}
async fn save(axum::Extension(admin): axum::Extension<bool>, Json(v): Json<V>) -> Reply {
    if !admin {
        return Err(DENY);
    }
    let k = v["key"].as_str().ok_or(BAD)?;
    if !matches!(k, "taxonomy" | "preferences" | "config" | "decisions") || !v["value"].is_object()
    {
        return Err(BAD);
    }
    if k == "decisions"
        && (!v["value"]["people"].is_object()
            || !v["value"]["offers"].is_object()
            || v["value"]["v"] != 1)
    {
        return Err(BAD);
    }
    let mut c = db().map_err(err)?;
    let t = c.transaction().map_err(err)?;
    t.execute("insert into journal(ts,op,detail) select unixepoch(),?,v from settings where k=? and k!='preferences'",[k,k]).map_err(err)?;
    t.execute(
        "insert or replace into settings values(?,?)",
        [k, &v["value"].to_string()],
    )
    .map_err(err)?;
    t.commit().map_err(err)?;
    ok(json!({"ok":true}))
}
async fn ticket(State(a): State<App>, Path(id): Path<i64>, r: Request) -> Reply {
    let mut m = a.inner.lock().unwrap();
    m.tickets.retain(|_, v| v.2.elapsed().as_secs() < 45);
    if m.tickets.len() > 100 {
        return Err(BUSY);
    }
    let k = random();
    m.tickets.insert(k.clone(), (token(&r), id, Instant::now()));
    ok(json!({"url":format!("/download/{k}")}))
}
pub async fn download(State(a): State<App>, Path(ticket): Path<String>, r: Request) -> Reply {
    let id = {
        let mut m = a.inner.lock().unwrap();
        let (s, id, at) = m.tickets.remove(&ticket).ok_or(NO)?;
        if at.elapsed().as_secs() >= 45
            || !m
                .sessions
                .get(&s)
                .is_some_and(|v| v.1.elapsed().as_secs() < 43200)
        {
            return Err(NO);
        }
        id
    };
    asset(State(a), Path(("file".into(), id)), Query(Params::new()), r).await
}
async fn bundle(State(a): State<App>, Json(ids): Json<Vec<i64>>) -> Reply {
    let _p = a.work.acquire().await.map_err(err)?;
    let data = worker(
        "media",
        &["bundle".into()],
        Some(json!(ids).to_string().into_bytes()),
    )
    .await?;
    let v: V = serde_json::from_slice(&data).map_err(err)?;
    let path = PathBuf::from(v["path"].as_str().ok_or(GONE)?);
    if path.parent() != Some(base().join("cache").as_path()) {
        return Err(GONE);
    }
    let out = serve(path.clone(), Request::new(Body::empty()), true).await;
    let _ = fs::remove_file(path);
    out
}
async fn semantic(State(a): State<App>, Json(v): Json<V>) -> Reply {
    let _p = a.work.acquire().await.map_err(err)?;
    let data = worker(
        "semantic",
        &["ask".into()],
        Some(v.to_string().into_bytes()),
    )
    .await?;
    ok(serde_json::from_slice(&data).map_err(err)?)
}
pub fn routes() -> Router<App> {
    Router::new()
        .route("/semantic", post(semantic))
        .route("/ticket/{id}", post(ticket))
        .route("/bundle", post(bundle))
        .route("/read/{name}", get(read))
        .route("/admin/save", post(save))
        .route("/asset/{kind}/{id}", get(asset))
        .route("/picture/{name}", get(picture))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn fixture() -> Connection {
        let c = Connection::open_in_memory().unwrap();
        c.execute_batch(r#"
            create table settings(k,v);
            insert into settings values('taxonomy','{"aliases":{"castle":"замок"},"types":["Maps/City"]}');
            create table files(id primary key,path,state);
            insert into files values(1,'kept.zip','live'),(2,'removed.zip','trash');
            create table sources(offer,fid);
            insert into sources values('other',1);
            create table items(id integer primary key, fid, member,name,title,kind,ext,size,who,pack,offer,grp,variant,edited,attr,stamp);
            insert into items values
            (1,1,0,'a.png','Castle','Maps/City','png',25,'A','B','first','g','v','{"tags":"fog, river"}','{}',1),
            (2,1,1,'b.png','Orc','Tokens','png',15,'A','B','first','h','w','{}','{}',1),
            (3,2,0,'c.png','Castle','Maps/City','png',40,'A','B','other','g','v','{}','{}',1);
            create virtual table search using fts5(title);
            insert into search(rowid,title) select id,title from items;
            create virtual table pages using fts5(iid unindexed,page unindexed,body);
            insert into pages values(2,1,'sword');
            create table mapoffer(id text primary key,labels text);
            insert into mapoffer values('first','["battle","city"]');
            create table mapsets(id integer primary key,family,title,label,position);
            insert into mapsets values(1,'castle','Castle','Day',0),(3,'castle','Castle','Hidden',2);
            create table mapitem(id integer primary key,labels text);
            insert into mapitem values(1,'["battle","city","grid","water"]'),(3,'["city"]');
            create table offers(id,creator,info);
            insert into offers values('first','A','{"title":"Castle","creator":"A","price":4}'),
            ('other','A','{"title":"Fog","creator":"A","price":0}');
        "#).unwrap();
        c
    }
    fn find(params: &[(&str, &str)]) -> V {
        let p = params
            .iter()
            .map(|(k, v)| (k.to_string(), v.to_string()))
            .collect();
        search(&fixture(), &p).unwrap()
    }
    #[test]
    fn bilingual_nested_category_excludes_trash() {
        let r = find(&[("q", "замок"), ("kind", "Maps"), ("tags", "fog,river")]);
        assert_eq!(r["total"], 1);
        assert_eq!(r["items"][0]["id"], 1);
        assert_eq!(find(&[("q", "sword")])["items"][0]["id"], 2);
    }
    #[test]
    fn map_filters_scope_counts_and_discovery() {
        let r = find(&[
            ("maps", "1"),
            ("maptype", "city"),
            ("terrain", "water"),
            ("grid", "grid"),
        ]);
        assert_eq!(r["total"], 1);
        assert_eq!(r["facets"][0], json!({"tag":"battle","n":1}));
        assert_eq!(find(&[("maptype", "city")])["total"], 1);
        assert_eq!(
            find(&[("maptype", "city"), ("grid", "gridless")])["total"],
            0
        );
        assert_eq!(
            find(&[("scope", "discover"), ("maptype", "battle")])["total"],
            1
        );
        assert_eq!(
            find(&[
                ("scope", "discover"),
                ("maptype", "battle"),
                ("cost", "free")
            ])["total"],
            0
        );
    }
    #[test]
    fn map_posts_rank_matching_files_without_leaking_withdrawn_members() {
        let db = fixture();
        db.execute_batch("insert into items select 4,1,2,'night.png','Night',kind,ext,size,who,pack,offer,grp,variant,edited,attr,stamp from items where id=1;
        insert into mapsets values(4,'castle','Castle','Night',1);
        insert into mapitem values(4,'[\"battle\",\"gridless\"]');").unwrap();
        let mut p = Params::from([
            ("mode".into(), "mapsets".into()),
            ("maps".into(), "1".into()),
        ]);
        let a = search(&db, &p).unwrap();
        assert_eq!(a["total"], 1);
        assert_eq!(a["items"][0]["id"], 1);
        assert_eq!(a["items"][0]["variationCount"], 2);
        assert_eq!(a["facets"][0], json!({"tag":"battle","n":1}));
        p.insert("grid".into(), "gridless".into());
        assert_eq!(search(&db, &p).unwrap()["items"][0]["id"], 4);
        assert_eq!(variations(&db, 4).unwrap().len(), 2);
    }

    #[test]
    fn alternate_offer_and_ranked_ids() {
        let r = find(&[("offer", "other"), ("ids", "2,3,1")]);
        assert_eq!(r["total"], 2);
        assert_eq!(r["items"][0]["id"], 2);
        assert_eq!(find(&[("ids", "")])["total"], 0);
    }
    #[test]
    fn price_does_not_imply_acquisition() {
        let r = find(&[("scope", "discover"), ("maxPrice", "2"), ("owned", "saved")]);
        assert_eq!(r["total"], 1);
        assert_eq!(r["items"][0]["info"]["title"], "Fog");
        assert_eq!(
            find(&[("scope", "discover"), ("owned", "missing")])["total"],
            1
        );
    }
}
