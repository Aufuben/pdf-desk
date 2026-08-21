# pdf-desk

命令行 PDF 工具：合并、拆页、旋转、压缩、去元数据、加水印。

## 安装

Python 3.11+。

```bash
pip install .
```

或：

```bash
pip install git+https://github.com/Aufuben/pdf-desk.git
```

## 用法

结果写到 `-o`。`--pages` 从 1 起，例如 `2`、`1-3`、`1-3,5`。

```bash
pdf-desk merge a.pdf b.pdf -o out.pdf
pdf-desk split in.pdf --pages 1-3,5 -o ./pages/
pdf-desk rotate in.pdf --pages 2 --degrees 90 -o out.pdf
pdf-desk compress in.pdf -o out.pdf
pdf-desk strip-meta in.pdf -o out.pdf
pdf-desk stamp in.pdf --text "仅供报销" -o out.pdf
```

`merge` 和 `compress` 默认去掉文档信息；要保留则加 `--keep-meta`。压不下去时 `compress` 以状态码 `2` 退出，不会写出更大的文件。

中文水印需要 TTF/OTF。找不到可用字体时用 `--font`：

```bash
pdf-desk stamp in.pdf --text "内部资料" --font /path/to/NotoSansSC-Regular.otf -o out.pdf
```

## 图形界面

可选本地窗口，功能与命令行相同。输入路径和输出路径始终显示为绝对路径。

```bash
pdf-desk gui
```

## 选项

| 命令 | 常用参数 |
| --- | --- |
| `compress` | `--max-image-px`（默认 1280），`--jpeg-quality`（默认 55） |
| `stamp` | `--font`，`--opacity`（默认 0.28），`--angle`（默认 35） |
| `rotate` | `--degrees` 必须是 90 的倍数 |

## English

Merge, split, rotate, compress, strip metadata, and watermark PDFs. Every command writes a new `-o` path. Optional local GUI: `pdf-desk gui`.

## 许可

MIT
