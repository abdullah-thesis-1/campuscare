# Tool and runtime versions (verified on the developer laptop)

| Tool | Version | Check |
| --- | --- | --- |
| Windows | 11 | `winver` |
| WSL | 2 | `wsl --status` |
| Git | 2.56.1 | `git --version` |
| Python | 3.13.14 | `py -3.13 --version` |
| Docker | 29.10.1, Compose v5.8.1 | `docker --version` |
| Node.js | 26.15.0 | `node -v` |
| Allure Report | 3.34.1 | `allure --version` |
| Java (Allure 2 fallback) | Temurin 25.0.4 | `java -version` |
| uv | 0.13.14 | `uv --version` |
| VS Code | 1.147.0 | `code --version` |
| Python packages | pinned in `requirements/*.txt` by `uv pip compile` | `pip list` |
