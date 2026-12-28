// Собираем автономный учебный пример из уже проверенной сборки Vite.
import { readFileSync,writeFileSync } from 'node:fs'
const read=path=>readFileSync(path,'utf8')
const licenses=['lucide','@fontsource-variable/manrope'].map(name=>read('node_modules/'+name+'/LICENSE')).join('\n')
const html=read('dist/index.html')
.replace(/<script [^>]+src="([^"]+)"[^>]*><\/script>/,(_,path)=>'<script type="module">'+read('dist'+path).replaceAll('</script','<\\/script')+'</script>')
.replace(/<link rel="stylesheet" [^>]*href="([^"]+)"[^>]*>/,(_,path)=>'<style>'+read('dist'+path).replace(/url\((\/assets\/[^)]+)\)/g,(_,font)=>'url(data:font/woff2;base64,'+readFileSync('dist'+font).toString('base64')+')')+'</style>')
writeFileSync('dist/Полис.html',html+'\n<!--\n'+licenses.replaceAll('--','—')+'\n-->')
