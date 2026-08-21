# pdf-desk

Local PDF toolkit for homework, reimbursement receipts, and contracts.

**No upload. No account. No LLM.** Files never leave this machine. Input PDFs are never overwritten — every command writes a new `-o` path.

```bash
pdf-desk merge a.pdf b.pdf -o out.pdf
pdf-desk split in.pdf --pages 1-3,5 -o ./pages/
pdf-desk rotate in.pdf --pages 2 --degrees 90 -o out.pdf
pdf-desk compress in.pdf -o out.pdf
pdf-desk strip-meta in.pdf -o out.pdf
pdf-desk stamp in.pdf --text "仅供报销" -o out.pdf
```

---

## 中文

给作业、报销单、合同用的**本地** PDF 工具。

**不上传、不联网、不用大模型。** 源文件只读，结果一律写到 `-o`，避免盖掉原件。

```bash
pdf-desk merge 封面.pdf 正文.pdf -o 作业提交.pdf
pdf-desk split 扫描件.pdf --pages 1-3,5 -o ./报销页/
pdf-desk rotate 合同.pdf --pages 2 --degrees 90 -o 合同-已转正.pdf
pdf-desk compress 扫描发票.pdf -o 发票-压缩.pdf
pdf-desk strip-meta 合同.pdf -o 合同-无作者.pdf
pdf-desk stamp 发票.pdf --text "仅供报销" -o 发票-水印.pdf
```

---

## Install / 安装

Python 3.11+

```bash
python -m pip install -e .
```

Or from a clone:

```bash
git clone https://github.com/Aufuben/pdf-desk.git
cd pdf-desk
python -m pip install -e .
```

---

## Commands / 命令

| Command | What it does |
| --- | --- |
| `merge` | Concatenate PDFs. Metadata is stripped by default. |
| `split` | Write each selected page to its own file in a directory. |
| `rotate` | Rotate selected pages by a multiple of 90°. |
| `compress` | Best-effort shrink: downsample/re-JPEG images, then pack streams. |
| `strip-meta` | Remove `/Author` `/Title` `/Creator` `/Producer` `/ModDate` (and XMP). |
| `stamp` | Diagonal watermark on every page. |

`--pages` is **1-based**. Examples: `2`, `1-3`, `1-3,5`.

`merge` and `compress` also accept `--keep-meta` if you really want to keep Info fields.

### Compress

Image-heavy scans usually shrink. A text-only PDF that is already compact often **cannot** shrink; `pdf-desk` then exits **non-zero** with:

```
could not shrink the PDF ...
```

That is intentional — it will not silently write a larger “compressed” file.

### Stamp / 中文水印

English stamps use the built-in Helvetica face. Chinese and other non-ASCII text need a TrueType/OpenType font:

1. Optional bundled `PdfDesk SC` subset (OFL) if present in `src/pdf_desk/fonts/`
2. Otherwise a system font such as STHeiti (macOS) or Noto Sans CJK / WenQuanYi (Linux)
3. Or pass `--font` yourself:

```bash
pdf-desk stamp in.pdf --text "内部资料·禁止外传" --font ~/Fonts/NotoSansSC-Regular.otf -o out.pdf
```

CI always tests the English watermark and that the `stamp` command exists. A Chinese `仅供报销` test runs when a usable font is available.

---

## Safety / 安全约定

- Inputs are opened **read-only**.
- If `-o` resolves to an input path, the command refuses and exits non-zero.
- No network calls at runtime. Tests generate PDFs with pypdf/reportlab.

---

## Development / 开发

```bash
python -m pip install -e ".[dev]"
pytest
```

GitHub Actions runs pytest on Python 3.11–3.13.

---

## License

[MIT](LICENSE) for the code.

If a `PdfDeskSC` subset is added under `src/pdf_desk/fonts/`, it must remain under the [SIL Open Font License 1.1](src/pdf_desk/fonts/OFL.txt) (Noto Sans SC lineage; reserved name “Noto” must not be reused).
