from pathlib import Path
import base64

def embed(html,folder):
    start='<!-- studio-review:begin -->'
    end='<!-- studio-review:end -->'
    if start in html:
        a,tail=html.split(start,1)
        html=a+tail.split(end,1)[1]
    engine=(folder/'engine.js').read_text(encoding='utf8')
    viewer=(folder/'viewer.js').read_text(encoding='utf8')
    css=(folder/'review.css').read_text(encoding='utf8')
    module=base64.b64encode((folder/'review.wasm').read_bytes()).decode()
    assert viewer.count('__WASM__')==1
    section=start+'<style>'+css+'</style>\n<script>\n(()=>{\n'+engine+'\n'+viewer.replace('__WASM__',module)+'\n})();\n</script>'+end
    assert html.count('</body>')==1
    return html.replace('</body>',section+'</body>')

if __name__=='__main__':
    folder=Path(__file__).resolve().parent
    html=folder.parents[1]/'3DCharaMakeStudio.html'
    html.write_bytes(embed(html.read_text(encoding='utf8'),folder).encode())
