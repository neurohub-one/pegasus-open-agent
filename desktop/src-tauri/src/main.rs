// Pegasus: janela desktop (Tauri) para a interface nova.
//
// O app não traz cópia da interface nem do backend: ele acha a pasta do Pegasus, sobe o servidor
// Python (pelo mesmo launcher dos atalhos, scripts/launch_pegasus.pyw --daemon-only) se ele ainda
// não estiver no ar, e abre http://127.0.0.1:<porta>/nova/ numa janela própria.
//
// Segurança: a página do servidor não recebe nenhuma API do Tauri (a capability só cobre a tela de
// carregamento local). A janela só navega dentro de 127.0.0.1:<porta>; links externos abrem no
// navegador padrão.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

use tauri::webview::NewWindowResponse;
use tauri::{Manager, Url, WebviewUrl, WebviewWindowBuilder};

const DEFAULT_PORT: u16 = 4790;
const START_TIMEOUT: Duration = Duration::from_secs(25);

fn is_root(p: &Path) -> bool {
    p.join("server.py").is_file() && p.join("scripts").join("launch_pegasus.pyw").is_file()
}

/// Pasta do Pegasus: PEGASUS_HOME (o launcher passa), a primeira pasta acima do executável (ou da
/// pasta atual) que tenha server.py e scripts/launch_pegasus.pyw, ou a última que deu certo
/// (lembrada em `remembered`, para o app instalado fora da pasta do Pegasus).
fn pegasus_root(remembered: Option<&Path>) -> Option<PathBuf> {
    if let Ok(home) = std::env::var("PEGASUS_HOME") {
        let p = PathBuf::from(home);
        if is_root(&p) {
            return Some(p);
        }
    }
    let starts = [std::env::current_exe().ok(), std::env::current_dir().ok()];
    for start in starts.into_iter().flatten() {
        if let Some(found) = start.ancestors().find(|p| is_root(p)) {
            return Some(found.to_path_buf());
        }
    }
    let saved = std::fs::read_to_string(remembered?).ok()?;
    let p = PathBuf::from(saved.trim());
    is_root(&p).then_some(p)
}

/// Arquivo (na pasta de configuração do app, fora do repositório) com a última pasta do Pegasus.
fn memory_file(app: &tauri::App) -> Option<PathBuf> {
    app.path().app_config_dir().ok().map(|d| d.join("pegasus_home.txt"))
}

fn remember_root(file: Option<&Path>, root: &Path) {
    if let Some(file) = file {
        if let Some(dir) = file.parent() {
            let _ = std::fs::create_dir_all(dir);
        }
        let _ = std::fs::write(file, root.to_string_lossy().as_bytes());
    }
}

/// Porta do .env (PEGASUS_PORT), como o launcher faz; padrão 4790.
fn read_port(root: Option<&Path>) -> u16 {
    let Some(root) = root else { return DEFAULT_PORT };
    let Ok(text) = std::fs::read_to_string(root.join(".env")) else { return DEFAULT_PORT };
    parse_port(&text).unwrap_or(DEFAULT_PORT)
}

fn parse_port(env: &str) -> Option<u16> {
    env.lines().find_map(|line| {
        let (key, value) = line.trim().split_once('=')?;
        if key.trim().eq_ignore_ascii_case("PEGASUS_PORT") {
            value.trim().trim_matches(|c| c == '"' || c == '\'').parse().ok()
        } else {
            None
        }
    })
}

/// GET /api/health respondendo {"ok": true, "app": "Pegasus"}.
fn is_healthy(port: u16) -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    let Ok(mut s) = TcpStream::connect_timeout(&addr, Duration::from_millis(800)) else { return false };
    let _ = s.set_read_timeout(Some(Duration::from_millis(1500)));
    let req = format!("GET /api/health HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nUser-Agent: Pegasus-Desktop/0.1\r\n\r\n");
    if s.write_all(req.as_bytes()).is_err() {
        return false;
    }
    let mut body = String::new();
    let _ = s.take(64 * 1024).read_to_string(&mut body);
    health_ok(&body)
}

fn health_ok(response: &str) -> bool {
    let compact: String = response.chars().filter(|c| !c.is_whitespace()).collect();
    response.starts_with("HTTP/1.") && response.contains(" 200 ") && compact.contains("\"app\":\"Pegasus\"")
}

/// Python do ambiente criado por `uv sync`; sem ele, o do sistema.
fn python_for(root: &Path) -> PathBuf {
    let venv = if cfg!(windows) {
        root.join(".venv").join("Scripts").join("pythonw.exe")
    } else {
        root.join(".venv").join("bin").join("python")
    };
    if venv.is_file() {
        venv
    } else if cfg!(windows) {
        PathBuf::from("pythonw.exe")
    } else {
        PathBuf::from("python3")
    }
}

fn start_backend(root: &Path) -> std::io::Result<()> {
    let mut cmd = Command::new(python_for(root));
    cmd.arg(root.join("scripts").join("launch_pegasus.pyw"))
        .arg("--daemon-only")
        .current_dir(root)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    cmd.spawn().map(|_| ())
}

/// Só o próprio servidor do Pegasus abre dentro da janela.
fn is_local(url: &Url, port: u16) -> bool {
    matches!(url.scheme(), "http") && url.host_str() == Some("127.0.0.1") && url.port() == Some(port)
}

fn is_app_page(url: &Url) -> bool {
    matches!(url.scheme(), "tauri" | "asset") || url.host_str() == Some("tauri.localhost")
}

fn open_outside(url: &Url) {
    if matches!(url.scheme(), "http" | "https" | "mailto") {
        let _ = tauri_plugin_opener::open_url(url.as_str(), None::<&str>);
    }
}

fn show_error(window: &tauri::WebviewWindow, title: &str, detail: &str) {
    let js = format!(
        "window.pegasusErro && window.pegasusErro({}, {})",
        serde_json_str(title),
        serde_json_str(detail)
    );
    let _ = window.eval(js);
}

/// Texto como literal JavaScript seguro (aspas, barras e quebras escapadas).
fn serde_json_str(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => {}
            '<' => out.push_str("\\u003c"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            // Segundo clique no atalho: traz a janela que já está aberta.
            if let Some(w) = app.get_webview_window("main") {
                let _ = w.unminimize();
                let _ = w.show();
                let _ = w.set_focus();
            }
        }))
        .setup(|app| {
            let memory = memory_file(app);
            let root = pegasus_root(memory.as_deref());
            if let Some(r) = root.as_deref() {
                remember_root(memory.as_deref(), r);
            }
            let port = read_port(root.as_deref());
            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("Pegasus")
                .inner_size(1280.0, 860.0)
                .min_inner_size(720.0, 520.0)
                .on_navigation(move |url| {
                    if is_local(url, port) || is_app_page(url) {
                        true
                    } else {
                        open_outside(url);
                        false
                    }
                })
                .on_new_window(move |url, _features| {
                    open_outside(&url);
                    NewWindowResponse::Deny
                })
                .build()?;

            std::thread::spawn(move || {
                if !is_healthy(port) {
                    let Some(root) = root.as_deref() else {
                        show_error(
                            &window,
                            "Não achei a pasta do Pegasus.",
                            "Rode o app de dentro da pasta do Pegasus ou defina a variável PEGASUS_HOME com o caminho dela.",
                        );
                        return;
                    };
                    if let Err(e) = start_backend(root) {
                        show_error(&window, "Não consegui iniciar o servidor do Pegasus.", &e.to_string());
                        return;
                    }
                    let deadline = Instant::now() + START_TIMEOUT;
                    while !is_healthy(port) {
                        if Instant::now() > deadline {
                            show_error(
                                &window,
                                "O servidor do Pegasus não respondeu.",
                                &format!(
                                    "Veja pegasus.log e launcher.log na pasta de dados do Pegasus e confira se a porta {port} está livre.\nSe for a primeira vez, rode `uv sync` na pasta do Pegasus."
                                ),
                            );
                            return;
                        }
                        std::thread::sleep(Duration::from_millis(300));
                    }
                }
                match Url::parse(&format!("http://127.0.0.1:{port}/nova/")) {
                    Ok(url) => {
                        let _ = window.navigate(url);
                    }
                    Err(e) => show_error(&window, "Endereço inválido.", &e.to_string()),
                }
            });
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("erro ao iniciar o Pegasus");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn porta_do_env() {
        assert_eq!(parse_port("GROQ=1\nPEGASUS_PORT = \"4800\"\n"), Some(4800));
        assert_eq!(parse_port("pegasus_port=4791"), Some(4791));
        assert_eq!(parse_port("OUTRA=1"), None);
        assert_eq!(parse_port("PEGASUS_PORT=abc"), None);
    }

    #[test]
    fn saude_do_backend() {
        let ok = "HTTP/1.1 200 OK\r\ncontent-type: application/json\r\n\r\n{\"ok\": true, \"app\": \"Pegasus\", \"port\": 4790}";
        assert!(health_ok(ok));
        assert!(!health_ok("HTTP/1.1 200 OK\r\n\r\n{\"ok\": true, \"app\": \"Outro\"}"));
        assert!(!health_ok("HTTP/1.1 500 Internal\r\n\r\n{\"app\": \"Pegasus\"}"));
        assert!(!health_ok(""));
    }

    #[test]
    fn so_o_servidor_local_abre_na_janela() {
        let u = |s: &str| Url::parse(s).unwrap();
        assert!(is_local(&u("http://127.0.0.1:4790/nova/"), 4790));
        assert!(!is_local(&u("http://127.0.0.1:4791/nova/"), 4790));
        assert!(!is_local(&u("http://localhost:4790/nova/"), 4790));
        assert!(!is_local(&u("https://exemplo.com/"), 4790));
        assert!(!is_local(&u("http://127.0.0.1.exemplo.com:4790/"), 4790));
    }

    #[test]
    fn texto_seguro_para_javascript() {
        assert_eq!(serde_json_str("a\"b\\c\nd</script>"), "\"a\\\"b\\\\c\\nd\\u003c/script>\"");
    }

    #[test]
    fn acha_a_pasta_do_pegasus() {
        // Rodando os testes de dentro do repositório, a pasta atual fica abaixo da raiz.
        let root = pegasus_root(None).expect("raiz do Pegasus");
        assert!(root.join("server.py").is_file());
        let dir = std::env::temp_dir().join(format!("pegasus-teste-{}", std::process::id()));
        let file = dir.join("pegasus_home.txt");
        remember_root(Some(&file), &root);
        assert_eq!(std::fs::read_to_string(&file).unwrap(), root.to_string_lossy());
        let _ = std::fs::remove_dir_all(dir);
    }
}
