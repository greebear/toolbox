# Git Identity

[← Toolbox](../README.en.md) · [简体中文](README.md) · **English**

Automatically select the commit author and committer by remote host. One configuration covers existing and newly cloned repositories, regardless of their location.

![Work and GitHub remotes select separate commit emails](identity.svg)

**Requirements** · Git 2.36+ and separate hosts. Use one identity per repository. Push credentials are unchanged.

Preview on macOS or Linux with Python 3.9+. Run from the Toolbox root.

```sh
python3 git-identity/identity.py
```

[Setup and undo](GUIDE.en.md#setup) · [Git-only setup](GUIDE.en.md#manual) · [Verify](GUIDE.en.md#verify) · [Agent prompt](GUIDE.en.md#agent)
