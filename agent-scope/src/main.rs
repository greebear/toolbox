use anyhow::{Context, Result};
use input::txt;
use model::*;
use serde_json::{Value as V, json};
use std::{
    fs,
    io::Read,
    os::unix::fs::PermissionsExt,
    path::{Path, PathBuf},
    process::{Command, Stdio},
};
mod archive;
mod bulk;
mod config;
mod db;
mod diagnosis;
mod evidence;
mod external;
mod feedback;
mod input;
mod model;
mod panel;
mod service;
const ADDR: &str = "127.0.0.1:17862";
/// 返回当前用户目录，测试使用独立 HOME。
fn home() -> PathBuf {
    std::env::var_os("HOME").expect("HOME").into()
}
/// 使用客户端指定的 Codex 根目录。
fn codex_dir() -> PathBuf {
    std::env::var_os("CODEX_HOME").map_or_else(|| home().join(".codex"), PathBuf::from)
}
/// 返回私有数据目录。
fn root() -> PathBuf {
    home().join(".agent-scope")
}
/// 当前时间，单位毫秒。
fn now() -> i64 {
    chrono::Utc::now().timestamp_millis()
}
/// 检查本地采集器套接字。
fn running() -> bool {
    std::os::unix::net::UnixStream::connect(root().join("run.sock")).is_ok()
}
/// 后台启动自身，等待本地服务监听。
fn start() -> Result<()> {
    if !running() {
        let mut child = Command::new(std::env::current_exe()?)
            .arg("serve")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::from(fs::File::create(root().join("service.log"))?))
            .spawn()?;
        for _ in 0..80 {
            if running() {
                break;
            }
            anyhow::ensure!(child.try_wait()?.is_none(), "启动失败，检查 service.log");
            std::thread::sleep(std::time::Duration::from_millis(25));
        }
        anyhow::ensure!(running(), "启动超时")
    }
    println!("http://{ADDR}");
    Ok(())
}
/// 按天回填，重复调用复用文件断点。
fn import(args: &[String]) -> Result<()> {
    let replay = args.iter().any(|s| s == "--replay");
    let options = args.iter().filter(|s| *s != "--replay").collect::<Vec<_>>();
    let days = match options.as_slice() {
        [] => 7,
        [f, d] if *f == "--days" => d.parse()?,
        _ => anyhow::bail!("import [--days N] [--replay]"),
    };
    anyhow::ensure!((1..=36500).contains(&days));
    let db = db::open()?;
    let rules = Rules::load()?;
    if replay {
        db.execute("DELETE FROM offsets", [])?;
    }
    if running() || !bulk::fresh(&db, &rules, days)? {
        for (a, d) in input::sources() {
            input::walk(&db, &rules, &d, a, days)?
        }
        archive::compact(&db, false)?;
    }
    println!(
        "{} calls",
        db.query_row("select count(*)+coalesce((select sum(n) from archive),0) from calls", [], |q| q
            .get::<_, i64>(0))?
    );
    Ok(())
}
/// 输出便于终端阅读的制表符分隔列表。
fn print_list(cmd: &str, args: &[String]) -> Result<()> {
    let filter = args.iter().find(|a| !a.starts_with("--")).map_or("", String::as_str);
    let scope = if args.iter().any(|a| a == "--external") { "external" } else { "all" };
    println!(
        "{}",
        match cmd {
            "tools" => "TOOL\tCALLS\tL1 ERR\tL2 ERR\tVERIFIED\tP95 MS\tSLOW",
            "errors" => "TOOL\tCODE\tREASON\tCALLS\tSESSIONS\tLAST MS\tFINGERPRINT",
            "issues" => "TOOL\tISSUE\tCALLS\tSESSIONS\tLAST MS\tSTATE",
            _ => "SESSION\tTIME MS\tTOOL\tL1\tL2\tL3\tMS\tID",
        }
    );
    let db = db::open()?;
    archive::snapshot(&db)?;
    for row in db::list(&db, cmd, filter, scope)?.as_array().unwrap() {
        let cells = row
            .as_array()
            .unwrap()
            .iter()
            .map(|v| v.as_str().map(str::to_owned).unwrap_or_else(|| v.to_string()));
        println!("{}", cells.collect::<Vec<_>>().join("\t"));
    }
    Ok(())
}
/// 根据子命令启动服务、导入、查询或管理配置。
fn run(cmd: &str, args: &[String]) -> Result<()> {
    match cmd {
        "install" | "uninstall" => configure(cmd, args)?,
        "compact" => archive::compact(&db::open()?, true)?,
        "serve" => service::serve()?,
        "start" => start()?,
        "open" => browser()?,
        "stop" => {
            if running() {
                service::send("stop")?
            }
        }
        "status" => println!("{} · {}", config::status(), if running() { "running" } else { "stopped" }),
        "import" => import(args)?,
        "errors" | "issues" | "tools" | "sessions" => print_list(cmd, args)?,
        _ => println!(
            "agent-scope compact | install [--dry-run] [--enhanced] | uninstall | start | stop | status | open | import [--days N] [--replay] | errors [TOOL] | issues | tools | sessions [ID] [--external|--all]"
        ),
    }
    Ok(())
}
/// 命令入口，Hook 无论投递成功与否都不干预客户端。
fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.first().is_some_and(|x| x == "hook") {
        if let Some(a) = args.get(1) {
            let _ = service::send(a);
        }
        println!("{{}}");
        return Ok(());
    }
    if !args.iter().any(|s| s == "--dry-run") {
        fs::create_dir_all(root())?;
        fs::set_permissions(root(), fs::Permissions::from_mode(0o700))?;
    }
    run(args.first().map_or("help", String::as_str), args.get(1..).unwrap_or_default())
}

/// 校验配置选项，未知选项禁止写入。
fn configure(cmd: &str, args: &[String]) -> Result<()> {
    anyhow::ensure!(args.iter().all(|s| s == "--dry-run" || s == "--enhanced"), "未知选项");
    config::setup(
        cmd == "uninstall",
        args.iter().any(|x| x == "--dry-run"),
        args.iter().any(|x| x == "--enhanced"),
    )
}
/// 打开系统浏览器查看本机服务。
fn browser() -> Result<()> {
    start()?;
    Command::new(if cfg!(target_os = "macos") { "open" } else { "xdg-open" })
        .arg(format!("http://{ADDR}"))
        .spawn()?;
    Ok(())
}
