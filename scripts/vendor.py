from pathlib import Path
import shutil
root=Path(__file__).resolve().parent.parent
vendor=root/'static/vendor';vendor.mkdir(exist_ok=True)
for source,name in [('marked/lib/marked.umd.js','marked.js'),('dompurify/dist/purify.min.js','purify.js'),('turndown/dist/turndown.js','turndown.js'),('katex/dist/katex.min.js','katex.min.js'),('katex/dist/katex.min.css','katex.min.css'),('katex/dist/contrib/auto-render.min.js','auto-render.min.js')]:
    shutil.copyfile(root/'node_modules'/source,vendor/name)
shutil.copytree(root/'node_modules/katex/dist/fonts',vendor/'fonts',dirs_exist_ok=True)
for package in ['marked','dompurify','turndown','katex']:
    for name in ['LICENSE','LICENSE.md','LICENSE.txt']:
        p=root/'node_modules'/package/name
        if p.exists():shutil.copyfile(p,vendor/(package+'-LICENSE.txt'));break
