use super::*;
use axum::extract::{Extension, Multipart};
use tokio::io::AsyncWriteExt;
pub async fn command(
    Extension(owner): Extension<bool>,
    State(a): State<App>,
    Json(v): Json<V>,
) -> Reply {
    if !owner {
        return Err(DENY);
    }
    if v["op"] == "upload" {
        return Err(BAD);
    }
    invoke(a, v).await
}
async fn invoke(a: App, v: V) -> Reply {
    let _p = a.work.acquire().await.map_err(err)?;
    let r = api::worker("manage", &[], Some(v.to_string().into_bytes())).await?;
    ok(serde_json::from_slice(&r).map_err(err)?)
}
struct Partial(PathBuf);
impl Drop for Partial {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.0);
    }
}
pub async fn upload(
    Extension(owner): Extension<bool>,
    State(a): State<App>,
    mut body: Multipart,
) -> Reply {
    if !owner {
        return Err(DENY);
    }
    let mut f = body.next_field().await.map_err(err)?.ok_or(BAD)?;
    let name = f.file_name().ok_or(BAD)?.to_owned();
    let id = random();
    let stage = Partial(base().join("staging").join(&id));
    let mut file = tokio::fs::File::create_new(&stage.0).await.map_err(err)?;
    let mut size = 0;
    while let Some(chunk) = f.chunk().await.map_err(err)? {
        size += chunk.len();
        if size > 1 << 30 {
            return Err(BAD);
        }
        file.write_all(&chunk).await.map_err(err)?;
    }
    if size == 0 {
        return Err(BAD);
    }
    file.sync_all().await.map_err(err)?;
    invoke(a, json!({"op":"upload","stage":id,"name":name})).await
}
pub async fn export(
    Extension(owner): Extension<bool>,
    Path(name): Path<String>,
    r: Request,
) -> Reply {
    if !owner {
        return Err(DENY);
    }
    if !matches!(
        name.as_str(),
        "FreeReview.csv"
            | "Offers.csv"
            | "Decisions.json"
            | "Queue.csv"
            | "Downloads.csv"
            | "History.jsonl"
            | "SHA256SUMS"
            | "Audit.txt"
    ) {
        return Err(BAD);
    }
    serve(base().join("exports").join(name), r, true).await
}
