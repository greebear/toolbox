/// macOS 链接器会独立记录标准库的绝对路径，发布时排除调试映射。
fn main() {
    println!("cargo:rerun-if-changed=scripts/remap.sh");
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos")
        && std::env::var("PROFILE").as_deref() == Ok("release")
    {
        println!("cargo:rustc-link-arg=-Wl,-S");
    }
}
