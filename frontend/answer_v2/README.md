# Answer V2 · Stage C1

本目录保存 R2 的 19 个构建输入，见 `SHA256SUMS`。入口为 `index.html` 和 `src/main.tsx`。
页面通过同源 API 连接隔离服务。包描述沿用原型元数据，不能据此判定数据来源。

在 Windows 的全新临时目录中检出或复制本目录，使用 Node 24.14.1、npm 11.11.0 和锁定的 Vite 6.4.6。以该副本为工作目录执行以下命令。

```powershell
npm.cmd ci --ignore-scripts --no-audit --no-fund
npm.cmd run build
Get-FileHash dist/index.html -Algorithm SHA256
```

安装需要访问 npm registry 或已填充的 npm 缓存。构建先运行 TypeScript 检查，再由 Vite 打包为单个 HTML。
预期 SHA-256 与仓库 `static/v2/index.html`（LF 规范化且无行尾空白）一致。

```text
3b74faf000411cffbb7a85e27978e19b755edd14c6444e590cd8bef233a71584
```

不要将依赖、构建缓存、环境配置或运行数据提交到仓库。验证无需覆盖已有 HTML。
