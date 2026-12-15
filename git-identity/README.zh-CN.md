# Git Identity

[← Toolbox](../README.zh-CN.md) · [English](README.md) · **简体中文**

根据远程仓库域名自动选择 Git 作者和提交者的姓名与邮箱。配置一次即可覆盖已有仓库和新克隆的仓库，无需调整项目目录。

![工作仓库和 GitHub 仓库分别匹配独立的提交邮箱](identity.svg)

**适用条件** · Git 2.36 及以上，工作与个人仓库使用不同域名，每个仓库仅对应一种身份。推送凭证保持不变。

在 macOS 或 Linux 上使用 Python 3.9 及以上版本，从仓库根目录预览配置。

```sh
python3 git-identity/identity.py
```

[配置与撤销](GUIDE.zh-CN.md#setup) · [纯 Git 配置](GUIDE.zh-CN.md#manual) · [验证身份](GUIDE.zh-CN.md#verify) · [AI 执行说明](GUIDE.zh-CN.md#agent)
