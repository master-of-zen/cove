mod admin;
mod api;
mod open;
use argon2::{
    Argon2, PasswordHash, PasswordHasher, PasswordVerifier,
    password_hash::{SaltString, rand_core::OsRng},
};
use axum::{
    Json, Router,
    body::Body,
    extract::{DefaultBodyLimit, Path, Query, Request, State},
    http::{StatusCode, header},
    middleware::{self, Next},
    response::{IntoResponse, Response},
    routing::{get, post},
};
use rand::{Rng, distributions::Alphanumeric};
use rusqlite::{Connection, OptionalExtension};
use serde_json::{Value as V, json};
use std::{
    collections::HashMap,
    env, fs,
    path::PathBuf,
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};
use tower::ServiceExt;
use tower_http::services::{ServeDir, ServeFile};
type Reply = Result<Response, (StatusCode, &'static str)>;
type ErrR = (StatusCode, &'static str);
const BAD: ErrR = (StatusCode::BAD_REQUEST, "Invalid request");
const NO: ErrR = (StatusCode::UNAUTHORIZED, "Sign in required");
const DENY: ErrR = (StatusCode::FORBIDDEN, "Administrator required");
const GONE: ErrR = (StatusCode::NOT_FOUND, "Unavailable");
const BUSY: ErrR = (StatusCode::TOO_MANY_REQUESTS, "Please retry later");
fn err(e: impl std::fmt::Display) -> ErrR {
    eprintln!("{e}");
    (StatusCode::INTERNAL_SERVER_ERROR, "Operation failed")
}
fn ok(v: V) -> Reply {
    Ok(Json(v).into_response())
}
fn random() -> String {
    rand::thread_rng()
        .sample_iter(&Alphanumeric)
        .take(48)
        .map(char::from)
        .collect()
}
fn hash(p: &str) -> String {
    Argon2::default()
        .hash_password(p.as_bytes(), &SaltString::generate(&mut OsRng))
        .unwrap()
        .to_string()
}
fn base() -> PathBuf {
    PathBuf::from(env::var_os("B").expect("B required"))
}
// Concurrent opens and WAL closes can deadlock in the bundled SQLite
// on this NAS. Serialize just the handle operations across both catalogues.
// Queries, preview generation and network transfers stay concurrent.
static SQL_HANDLES: Mutex<()> = Mutex::new(());
struct Database(Option<Connection>);

impl Database {
    fn open(path: PathBuf, flags: rusqlite::OpenFlags) -> rusqlite::Result<Self> {
        let _guard = SQL_HANDLES.lock().unwrap_or_else(|e| e.into_inner());
        Connection::open_with_flags(path, flags).map(|c| Self(Some(c)))
    }
}

impl std::ops::Deref for Database {
    type Target = Connection;

    fn deref(&self) -> &Connection {
        self.0.as_ref().expect("only taken during drop")
    }
}

impl std::ops::DerefMut for Database {
    fn deref_mut(&mut self) -> &mut Connection {
        self.0.as_mut().expect("only taken during drop")
    }
}

impl Drop for Database {
    fn drop(&mut self) {
        let _guard = SQL_HANDLES.lock().unwrap_or_else(|e| e.into_inner());
        drop(self.0.take());
    }
}

fn db() -> anyhow::Result<Database> {
    let c = Database::open(base().join("data/atlas.db"), rusqlite::OpenFlags::default())?;
    c.busy_timeout(Duration::from_secs(12))?;
    c.execute_batch("pragma foreign_keys=on; pragma temp_store=memory;")?;
    Ok(c)
}
#[derive(Default)]
struct Inner {
    sessions: HashMap<String, (bool, Instant)>,
    attempts: Vec<Instant>,
    tickets: HashMap<String, (String, i64, Instant)>,
}
#[derive(Clone)]
struct App {
    inner: Arc<Mutex<Inner>>,
    work: Arc<tokio::sync::Semaphore>,
    guests: Arc<tokio::sync::Semaphore>,
}
fn token(r: &Request) -> String {
    r.headers()
        .get(header::AUTHORIZATION)
        .and_then(|h| h.to_str().ok())
        .and_then(|h| h.strip_prefix("Bearer "))
        .unwrap_or("")
        .to_string()
}
async fn auth(State(app): State<App>, mut r: Request, next: Next) -> Reply {
    let id = token(&r);
    let admin = app
        .inner
        .lock()
        .unwrap()
        .sessions
        .get(&id)
        .filter(|s| s.1.elapsed() < Duration::from_secs(43200))
        .map(|s| s.0)
        .ok_or(NO)?;
    r.extensions_mut().insert(admin);
    if r.uri().path().starts_with("/admin/") && !admin {
        return Err(DENY);
    }
    if r.uri().path() == "/logout" {
        app.inner.lock().unwrap().sessions.remove(&id);
        return ok(json!({"ok":true}));
    }
    Ok(next.run(r).await)
}
async fn signin(State(a): State<App>, Json(v): Json<V>) -> Reply {
    let admin = v["role"] == "admin";
    let password = v["password"]
        .as_str()
        .filter(|p| p.len() <= 256)
        .ok_or(BAD)?
        .to_string();
    {
        let mut m = a.inner.lock().unwrap();
        m.attempts.retain(|t| t.elapsed().as_secs() < 60);
        if m.attempts.len() >= 12 {
            return Err(BUSY);
        }
        m.attempts.push(Instant::now());
    }
    let valid = tokio::task::spawn_blocking(move || {
        let s = fs::read_to_string(base().join(if admin {
            "private/admin.hash"
        } else {
            "private/viewer.hash"
        }))
        .unwrap_or_default();
        PasswordHash::new(s.trim()).is_ok_and(|h| {
            Argon2::default()
                .verify_password(password.as_bytes(), &h)
                .is_ok()
        })
    })
    .await
    .map_err(err)?;
    if !valid {
        return Err(NO);
    }
    let id = random();
    let mut m = a.inner.lock().unwrap();
    m.sessions.retain(|_, x| x.1.elapsed().as_secs() < 43200);
    m.sessions.insert(id.clone(), (admin, Instant::now()));
    ok(json!({"token":id,"admin":admin}))
}
async fn rotate(State(a): State<App>, Json(v): Json<V>) -> Reply {
    let admin = v["role"] == "admin";
    let p = v["password"]
        .as_str()
        .filter(|x| (16..=256).contains(&x.len()))
        .ok_or(BAD)?
        .to_owned();
    let path = base().join(if admin {
        "private/admin.hash"
    } else {
        "private/viewer.hash"
    });
    let h = tokio::task::spawn_blocking(move || hash(&p))
        .await
        .map_err(err)?;
    fs::write(path.with_extension("new"), h).map_err(err)?;
    fs::rename(path.with_extension("new"), &path).map_err(err)?;
    let _ = fs::remove_file(path.with_extension("txt"));
    a.inner.lock().unwrap().sessions.retain(|_, x| x.0 != admin);
    ok(json!({"ok":true}))
}
async fn serve(p: PathBuf, r: Request, attachment: bool) -> Reply {
    let name = p
        .file_name()
        .unwrap_or_default()
        .to_string_lossy()
        .to_string();
    let mut res = ServeFile::new(p).oneshot(r).await.unwrap().into_response();
    if attachment {
        let n = name
            .chars()
            .map(|c| {
                if c.is_ascii_alphanumeric() || " .-_".contains(c) {
                    c
                } else {
                    '_'
                }
            })
            .collect::<String>();
        let encoded = name
            .bytes()
            .map(|b| format!("%{b:02X}"))
            .collect::<String>();
        res.headers_mut().insert(
            header::CONTENT_DISPOSITION,
            format!("attachment; filename=\"{n}\"; filename*=UTF-8''{encoded}")
                .parse()
                .map_err(err)?,
        );
        res.headers_mut().insert(
            header::CONTENT_TYPE,
            "application/octet-stream".parse().unwrap(),
        );
    }
    Ok(res)
}
async fn status() -> Reply {
    ok(json!({"ok":true,"version":env!("CARGO_PKG_VERSION")}))
}
#[tokio::main]
async fn main() -> anyhow::Result<()> {
    let b = base().canonicalize()?;
    anyhow::ensure!(b.join("private").is_dir() && b.join("data").is_dir());
    if env::args().nth(1).as_deref() == Some("init") {
        use std::io::Write;
        use std::os::unix::fs::OpenOptionsExt;
        for role in ["viewer", "admin"] {
            let path = b.join(format!("private/{role}.hash"));
            if path.exists() {
                continue;
            }
            let pw = random();
            let mut f = fs::OpenOptions::new()
                .write(true)
                .create_new(true)
                .mode(0o600)
                .open(b.join(format!("private/{role}.txt")))?;
            writeln!(f, "{pw}")?;
            fs::write(path, hash(&pw))?;
        }
        return Ok(());
    }
    db()?.execute_batch(
        "pragma journal_mode=WAL;create table if not exists settings(k text primary key,v text);",
    )?;
    let a = App {
        inner: Default::default(),
        work: Arc::new(tokio::sync::Semaphore::new(4)),
        guests: Arc::new(tokio::sync::Semaphore::new(3)),
    };
    let api = Router::new()
        .merge(api::routes())
        .route("/logout", post(status))
        .route("/admin/password", post(rotate))
        .route(
            "/admin/upload",
            post(admin::upload).layer(DefaultBodyLimit::max((1 << 30) + 65536)),
        )
        .route("/admin/command", post(admin::command))
        .route("/admin/export/{name}", get(admin::export))
        .route("/status", get(status))
        .route_layer(middleware::from_fn_with_state(a.clone(), auth))
        .route("/login", post(signin));
    let router=Router::new().nest("/open",open::routes()).nest("/api",api).route("/download/{ticket}",get(api::download)).fallback_service(ServeDir::new(b.join(if env::var_os("COVE_STAGE_WEB").is_some(){"stage-web"}else{"public"})))
.layer(DefaultBodyLimit::max(4*1024*1024))
.layer(middleware::from_fn(|r:Request,next:Next|async move{let mut res=next.run(r).await;
for (k,v) in [("cache-control","private, no-store"),("referrer-policy","no-referrer"),("x-content-type-options","nosniff"),("x-frame-options","DENY"),("content-security-policy","default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self' blob:; worker-src 'self' blob:; connect-src 'self' blob:")]{res.headers_mut().insert(k,v.parse().unwrap());}res}))
.with_state(a);
    let listener = tokio::net::TcpListener::bind((
        std::net::Ipv4Addr::LOCALHOST,
        env::var("COVE_TEST_PORT")
            .ok()
            .and_then(|n| n.parse::<u16>().ok())
            .unwrap_or(1337),
    ))
    .await?;
    // Send small thumbnails immediately even when the HTTP headers and
    // streamed body are separate writes on a reused connection.
    use axum::serve::ListenerExt;
    let listener = listener.tap_io(|stream| {
        if let Err(e) = stream.set_nodelay(true) {
            eprintln!("TCP_NODELAY: {e}");
        }
    });
    axum::serve(listener, router).await?;
    Ok(())
}
