import {build} from 'esbuild'
import {mkdir, writeFile} from 'node:fs/promises'
import {createHash} from 'node:crypto'
import {fileURLToPath} from 'node:url'
process.chdir(fileURLToPath(new URL('.',import.meta.url)))
const bundle = await build({entryPoints:['src/main.tsx'],bundle:true,loader:{'.png':'dataurl'},format:'iife',target:'chrome108',minify:true,charset:'utf8',write:false,outdir:'dist',legalComments:'eof',define:{'process.env.NODE_ENV':'"production"'}})
const script=bundle.outputFiles.find(file=>file.path.endsWith('.js')).text.replaceAll(/<\/script/gi,'<\\/script')
const style=bundle.outputFiles.find(file=>file.path.endsWith('.css')).text
const digest=createHash('sha256').update(script).digest('base64')
const html='<!doctype html><html lang="zh-CN"><head><meta charset="UTF-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'sha256-'+digest+'\'; style-src \'unsafe-inline\'; img-src data:; object-src \'none\'; base-uri \'none\'; form-action \'none\'"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Liang SC Manager</title><style>'+style+'</style></head><body><div id="root"></div><script>'+script+'</script></body></html>'
if(Buffer.byteLength(html,'utf16le')>=2*1024*1024)throw Error('WebView2 inline content limit')
await mkdir('dist',{recursive:true})
await writeFile('dist/index.html',html)
console.log('Offline UI:',Buffer.byteLength(html),'bytes')
