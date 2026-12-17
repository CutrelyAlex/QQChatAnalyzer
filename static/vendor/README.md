# 本地图表依赖

打开分析视图时按需加载以下 npm 发布包的本地浏览器构建，离线使用时无须安装 Node.js。两个版本沿用项目切换到本地资源前的版本。

| 包与版本 | 包内路径 | 许可 | SHA-256 |
| --- | --- | --- | --- |
| chart.js@4.4.0 | dist/chart.umd.js | [MIT](chart.js-LICENSE.md) | 321e3a3fa98da4aaa957d10be57cbb514de0989eed8f9d726b5d05902cd01904 |
| vis-network@9.1.2 | dist/vis-network.min.js | [MIT](vis-network-LICENSE-MIT) 或 [Apache-2.0](vis-network-LICENSE-APACHE-2.0) | 6e30a2350474cdf92a0932c6d55b8adcb91929066817ed3eec7b87907a4612f3 |

在空目录运行以下命令可以获得原始发布包。

~~~sh
npm pack --ignore-scripts chart.js@4.4.0 vis-network@9.1.2
~~~

解压后从各包的 package 目录中按表格路径取出脚本，保留原始字节，核对 SHA-256。更新时一并复制包根目录下的许可文件，在文件名前加上包名和连字符。
