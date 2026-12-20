import {useCallback,useEffect,useMemo,useRef,useState,type ReactNode} from 'react'
import {createRoot} from 'react-dom/client'
import * as Dialog from '@radix-ui/react-dialog'
import {AccountDirectory,ScopePicker,useDirectory,type Owner,type Profile,type Scope} from './Accounts'
import {Clapperboard,Keyboard,Archive,Settings2,History,ChevronDown,RefreshCw,Pause,Play,Check,CheckCircle2,ChevronRight,FolderOpen,Sun,Moon,Monitor,ShieldCheck,ArrowDownToLine,UsersRound,FolderCog,Palette,PencilLine,X,LoaderCircle,AlertCircle,HardDrive,Database,UserRound,Globe2,ArrowLeft,Undo2} from 'lucide-react'
import './ui.css'
import Keys from './Keys'
import Library from './Library'
import WindowControls from './WindowControls'

type Prefs=Record<string,any>
type Model={accounts:Owner[];profiles:Profile[];presets:{id:string;name:string;description:string}[];root:string;installed:boolean;install?:string;replays:any[];saves:any[];version:string;updates:boolean;skipped:number;prefs:Prefs;checking?:boolean}
type Page='keys'|'replays'|'saves'|'settings'
type Update={version:string;notes:string;channel?:'stable'|'beta'}
type RequestArgs=Record<string,unknown>
type Response={id:string;error?:string;value?:any}
declare global{ interface Window {ipc?:{postMessage:(message:string)=>void};__liangReceive?:(response:Response)=>void;__liangClose?:()=>void} }
let sequence=0
const waiting=new Map<string,{ok:(value:any)=>void;fail:(error:Error)=>void}>()
function invoke<T=any>(action:string,args:RequestArgs={}):Promise<T>{
  return new Promise((ok,fail)=>{
    if(!window.ipc){fail(new Error('请通过 Liang SC Manager 桌面程序打开。'));return}
    const id=String(++sequence)
    waiting.set(id,{ok,fail})
    try{window.ipc.postMessage(JSON.stringify({id,action,args}))}catch(error){waiting.delete(id);fail(error)}
  })
}
window.__liangReceive=({id,error,value})=>{const task=waiting.get(id); if(!task)return; waiting.delete(id);if(error)task.fail(new Error(error));else task.ok(value)}
const explain=(error:unknown)=>error instanceof Error?error.message:String(error)
function Modal({title,children,close,locked=false}:{title:string;children:ReactNode;close:()=>void;locked?:boolean}){
  return <Dialog.Root open onOpenChange={open=>{if(!open&&!locked)close()}}><Dialog.Portal><Dialog.Overlay className="scrim"/><Dialog.Content className="sheet" aria-describedby={undefined}><header><Dialog.Title>{title}</Dialog.Title><Dialog.Close className="icon" disabled={locked} aria-label="关闭"><X/></Dialog.Close></header>{children}</Dialog.Content></Dialog.Portal></Dialog.Root>
}
type RecordItem={path:string;status:string;current:string|null;canRestore:boolean}
type Receipt={id:string;title:string;date:string;state:string;items:RecordItem[]}
function Recovery({close,refresh,notice}:{close:()=>void;refresh:()=>Promise<void>;notice:(s:string)=>void}){
 const [records,setRecords]=useState<Receipt[]>(),[record,setRecord]=useState<Receipt>(),[chosen,select]=useState<number[]>([]),[confirm,setConfirm]=useState(false),[busy,setBusy]=useState(false),[error,fail]=useState('')
 useEffect(()=>{invoke<Receipt[]>('history').then(setRecords).catch(reason=>fail(explain(reason)))},[])
 async function restore(){if(!record||!chosen.length)return;setBusy(true);fail('');try{await invoke('restore',{id:record.id,confirmed:true,selection:chosen.map(index=>({index,current:record.items[index].current}))});await refresh();notice('恢复完成，可在最新记录里撤销。');close()}catch(reason){fail(explain(reason));setConfirm(false)}finally{setBusy(false)}}
 return <Modal title={confirm?'确认恢复 '+chosen.length+' 项':record?.title||'备份与恢复'} close={close} locked={busy}>
 {error&&<p className="bad">{error}</p>}{!records&&!error&&<p>正在核对备份与当前文件…</p>}{records?.length===0&&<p>还没有备份。你可以在存档页选择进度并创建备份，修改快捷键前也会自动保留原件。</p>}
 {!record?records?.map(item=><button className="receipt" key={item.id} onClick={()=>{setRecord(item);select([]);fail('')}}><History/><span><b>{item.title}</b><small>{item.date} · {item.items.length} 项 · {item.state==='completed'?'操作完成':item.state==='corrupt'?'记录损坏':'操作中断，请核对'}</small></span><ChevronRight/></button>):<>
 <p>{confirm?'请退出游戏与编辑器。将恢复勾选的版本，操作前会备份现有文件；撤销新建操作会移除当时新建的文件。':'根据当前文件内容核对结果。选中要恢复的文件，再查看将执行的变更。'}</p>
 <div className="versions">{record.items.map((item,index)=>confirm&&!chosen.includes(index)?null:<label key={index}><input type="checkbox" checked={chosen.includes(index)} disabled={confirm||!item.canRestore} onChange={()=>select(values=>values.includes(index)?values.filter(value=>value!==index):[...values,index])}/><span><b>{item.path}</b><small>{item.status}</small></span></label>)}</div>
 <footer><button className="btn" disabled={busy} onClick={()=>confirm?setConfirm(false):setRecord(undefined)}><ArrowLeft/>返回</button><button className="primary" disabled={busy||!chosen.length} onClick={()=>confirm?void restore():setConfirm(true)}>{busy?'正在恢复…':confirm?'确认恢复':'预览恢复 · '+chosen.length+' 项'}</button></footer></>}</Modal>
}
const pages=[['replays','录像库',Clapperboard],['keys','快捷键',Keyboard],['saves','地图存档',Archive]] as const
const settings=[['people','账号与角色',UsersRound],['paths','资料位置',FolderCog],['appearance','外观',Palette],['update','版本与更新',ArrowDownToLine]] as const
function Setting({title,note,children}:{title:string;note?:string;children:ReactNode}){return <div className="setting"><div><b>{title}</b><small>{note}</small></div><div>{children}</div></div>}
function Settings({data,directory,prefer,refresh,scan,updates,history,notice,scope,onScope}:{data:Model;directory:ReturnType<typeof useDirectory>;prefer:(changes:Prefs)=>Promise<void>;refresh:()=>Promise<void>;scan:(action:string)=>Promise<void>;updates:ReactNode;history:()=>void;notice:(msg:string)=>void;scope:Scope;onScope:(scope:Scope)=>void}){
 const [tab,setTab]=useState('people'),[rename,setRename]=useState<{key:string;name:string;original:string}>(),[reset,setReset]=useState(false)
 const edit=(key:string,name:string)=><button className="icon" title="编辑显示名称" aria-label={'编辑名称 '+name} onClick={()=>setRename({key,name:data.prefs.aliases?.[key]||'',original:name})}><PencilLine/></button>
 async function saveAlias(){if(!rename)return;try{await prefer({aliases:{...data.prefs.aliases,[rename.key]:rename.name.trim()}});await refresh();setRename(undefined);notice('已更新本机显示名称')}catch(error){notice(explain(error))}}
 const choose=(action:string)=>void scan(action).catch(reason=>notice(explain(reason)))
 return <div className="settings"><h1>设置</h1><div className="setting-body"><nav>{settings.map(([key,name,Icon])=><button key={key} aria-current={tab===key} onClick={()=>setTab(key)}><Icon/>{name}</button>)}</nav><div className="setting-scroll" key={tab}>
 {tab==='people'&&<AccountDirectory key={data.root} directory={directory} scope={scope} change={onScope} edit={edit} paths={()=>setTab('paths')}/>}
 {tab==='paths'&&<><h2>资料位置</h2><p>游戏文档存放录像、存档和方案。从安装目录读取游戏快捷键预设，并核对录像的打开方式。</p><section>{[['游戏文档',data.root,'Root'],['游戏安装目录',data.install||'未找到，不影响本地浏览','Install']].map(([title,path,action])=><Setting key={action} title={title} note={path}><button className="btn" onClick={()=>choose('choose'+action)}><FolderOpen/>选择</button><button className="icon" title="恢复自动查找" onClick={()=>choose('reset'+action)}><Undo2/></button></Setting>)}</section><section><Setting title="备份与恢复" note="按操作时间找回旧方案、游戏存档和录像。"><button className="btn" onClick={history}>查看记录</button></Setting><Setting title="录像索引" note="重新读取地图、玩家和存档线索，保留收藏与备注。"><button className="btn" onClick={()=>setReset(true)}>重建索引</button></Setting></section></>}
 {tab==='appearance'&&<><h2>外观</h2><p>选择窗口配色和切页效果。</p><div className="themes">{([['light','浅色',Sun],['dark','深色',Moon],['system','跟随系统',Monitor]] as const).map(([key,title,Icon])=><button className={'theme '+key} aria-pressed={(data.prefs.theme||'system')===key} key={key} onClick={()=>void prefer({theme:key})}><div className="mini"><i/><i/><i/></div><span><Icon/>{title}{(data.prefs.theme||'system')===key&&<Check/>}</span></button>)}</div><section><Setting title="减少动效" note="关闭页面切换动画。系统减弱动效设置始终优先。"><button className="toggle" aria-label="减少动效" role="switch" aria-checked={data.prefs.motion===false} onClick={()=>void prefer({motion:data.prefs.motion===false})}/></Setting></section></>}
 {tab==='update'&&<><h2>版本与更新</h2><p>Liang SC Manager　{data.version}　·　Windows x64　·　MIT</p>{updates}<section><Setting title="隐私" note="账号信息、游戏资料和备份保存在这台电脑上。只有启用的更新功能会请求发布源。"><ShieldCheck/></Setting></section></>}
 </div></div>
 {rename&&<Modal title="编辑显示名称" close={()=>setRename(undefined)}><p>只在本机管理器里生效。留空将恢复自动识别的名称。</p><input autoFocus className="field" placeholder={rename.original} value={rename.name} maxLength={42} onKeyDown={event=>{if(event.key==='Enter'&&!event.nativeEvent.isComposing)void saveAlias()}} onChange={event=>setRename({...rename,name:event.target.value})}/><footer><button className="btn" onClick={()=>setRename(undefined)}>取消</button><button className="primary" onClick={saveAlias}>保存名称</button></footer></Modal>}
 {reset&&<Modal title="重新建立录像索引？" close={()=>setReset(false)}><p>将清除本地解析缓存并开始后台读取。备注、收藏、备份和游戏文件都将保留。</p><footer><button className="btn" onClick={()=>setReset(false)}>取消</button><button className="primary" onClick={()=>{setReset(false);choose('resetCache')}}>开始重建</button></footer></Modal>}
 </div>
}
function App(){
 const [data,setData]=useState<Model>(),[page,setPage]=useState<Page>('keys'),[scope,setScope]=useState<Scope>({account:'',profile:''})
 const directory=useDirectory(data?.accounts,data?.profiles)
 const [error,setError]=useState(''),[note,notice]=useState(''),[history,showHistory]=useState(false),[dirty,setDirty]=useState(false),[paused,setPaused]=useState(false),[loading,setLoading]=useState(true)
 const [pending,setPending]=useState<()=>void>(),[update,setUpdate]=useState<Update|null>(null),[state,stage]=useState(''),[install,setInstall]=useState(false),[ready,setReady]=useState(false),[defer,later]=useState(false)
 const generation=useRef(0),updates=useRef(0),queue=useRef(Promise.resolve()),lock=useRef(false),[remaining,setRemaining]=useState(0)
 const [editorVersion,resetEditor]=useState(0)
 const closing=useRef(false)
 const switchingRoot=useRef(false)
 const cancel=useCallback(()=>{
   updates.current++
   stage('')
   void invoke('updateCancel').catch(reason=>notice(explain(reason)))
 },[])
 const theme=data?.prefs.theme||'system'
 useEffect(()=>{document.documentElement.dataset.theme=theme;document.documentElement.dataset.motion=String(data?.prefs.motion!==false)},[theme,data?.prefs.motion])
 useEffect(()=>{if(note){const timeout=window.setTimeout(()=>notice(''),3200);return()=>clearTimeout(timeout)}},[note])
 const scan=useCallback(async(action:string)=>{
    if(lock.current)throw new Error('正在刷新资料，请稍候。')
    lock.current=true;setLoading(true);setError('')
    if(action==='chooseRoot'||action==='resetRoot'){
      switchingRoot.current=true
      cancel()
      setUpdate(null);setReady(false);setInstall(false);later(false)
    }
    try{await queue.current
      const next=await invoke<Model>(action,{confirmed:action==='resetCache'});generation.current++
      setScope(previous=>{const saved=next.prefs.scope;const desired=['bootstrap','chooseRoot','resetRoot'].includes(action)?saved:previous
        const account=next.accounts.some(owner=>owner.id===desired?.account)||desired?.account===''?desired.account:next.accounts[0]?.id||''
        const profile=next.profiles.some(role=>role.account===account&&role.id===desired?.profile)?desired.profile:''
        return {account,profile}})
      setData(next)
    }catch(reason){if(!generation.current)setError(explain(reason));throw reason}
    finally{switchingRoot.current=false;lock.current=false;setLoading(false)}
 },[cancel])
 const refresh=useCallback(()=>scan('snapshot'),[scan])
 const reloadEditor=async()=>{await refresh();resetEditor(value=>value+1)}
 const rescan=()=>void reloadEditor().catch(reason=>notice(explain(reason)))
 useEffect(()=>{void scan('bootstrap').catch(()=>{})},[scan])
 const prefer=useCallback((changes:Prefs)=>{
   const revision=generation.current
   const task=queue.current.then(async()=>{
     if(revision!==generation.current||switchingRoot.current)throw new Error('资料目录正在切换，请重新操作。')
     const prefs=await invoke('preferences',{changes})
     if(revision===generation.current)setData(old=>old?{...old,prefs}:old)
   })
   queue.current=task.catch(reason=>notice(explain(reason)));return task
 },[])
 const revision=generation.current
 useEffect(()=>{if(!data||data.checking||loading)return
   let obsolete=false
   const rows=data.replays.filter(entry=>!entry.summary?.events_checked)
   setRemaining(rows.length)
   if(paused)return
   rows.sort((left,right)=>Number(right.account===scope.account)-Number(left.account===scope.account))
   async function process(){
     for(let start=0;start<rows.length&&!obsolete;start+=16){
       const ids=rows.slice(start,start+16).map(row=>row.id)
       const values=await invoke('batch',{ids,last:start+16>=rows.length})
       if(obsolete||revision!==generation.current)return
       setData(previous=>previous?{...previous,replays:previous.replays.map(row=>values[row.id]?{...row,summary:values[row.id]}:row)}:previous)
       setRemaining(Math.max(0,rows.length-start-16))
       await new Promise(resolve=>setTimeout(resolve,16))
     }
   }
   void process().catch(reason=>{if(!obsolete&&revision===generation.current){notice(explain(reason));setPaused(true)}});return()=>{obsolete=true}
 },[revision,paused,scope.account,loading])
 useEffect(()=>{if(!data?.checking)return;let stopped=false
   async function audit(){
     if(!data)return
     async function waitFor(selector:string){
       for(let attempt=0;attempt<60;attempt++){
         if(document.querySelector(selector))return
         await new Promise(resolve=>setTimeout(resolve,30))
       }
       throw Error('页面未就绪')
     }
     await waitFor('.keys-inspect .keys-big-cap')
     await waitFor('.window-controls .window-close')
     await invoke('uiReady')
     if(new Set(data.presets.map(item=>item.id)).size!==7)throw Error('预设缺失')
     for(const item of data.presets){
       const result=await invoke('keysView',{name:'',account:'',preset:item.id})
       const globals=result.commands?.filter((row:any)=>row.section==='Hotkeys')
       if(result.preset!==item.id||!globals?.length||globals.some((row:any)=>
         !row.group||!row.name||!Array.isArray(row.keys)||(result.source==='game'&&row.unresolved)))throw Error('预设读取不一致')
     }
     if(data.replays.length)await invoke('batch',{ids:[data.replays[0].id],last:true})
     await invoke('history')
     if(stopped)return
     for(const next of ['replays','saves','settings'] as Page[]){
       setPage(next)
       await waitFor('main [data-screen="'+next+'"] h1')
     }
     await invoke('finish')
   }
   void audit().catch(reason=>{setError(explain(reason));void invoke('checkFailed')});return()=>{stopped=true}
 },[revision])
 function guard(next:()=>void){if(dirty)setPending(()=>next);else next()}
 function change(next:Scope){if(page==='keys'&&next.account===switchOwner)return;guard(()=>{setScope(next);void prefer({scope:next})})}
 const mode=Number(data?.prefs.updateMode||0)
 const channel:'stable'|'beta'=data?.prefs.updateChannel==='beta'?'beta':'stable'
 async function download(manifest:Update){
   if(switchingRoot.current||closing.current)return
   const ticket=++updates.current
   stage('正在下载并核对安装包…')
   try{
     await invoke('updateDownload',{manifest,channel})
     if(ticket!==updates.current)return
     setReady(true);later(false);notice('更新已下载，可以退出安装。')
   }catch(reason){if(ticket===updates.current)notice(explain(reason))}
   finally{if(ticket===updates.current)stage('')}
 }
 async function check(automatic=false){
   if(!data?.updates||state||data.checking||update||closing.current||switchingRoot.current)return
   const elapsed=Date.now()-Number(data.prefs.lastCheck||0)
   if(automatic&&(!mode||(elapsed>=0&&elapsed<86400000)))return
   const ticket=++updates.current
   stage('正在检查更新…')
   try{
     const manifest=await invoke<Update|null>('updateCheck',{channel})
     if(ticket!==updates.current)return
     await prefer({lastCheck:Date.now()})
     if(ticket!==updates.current)return
     setUpdate(manifest)
     if(!manifest&&!automatic)notice('已是最新版本')
     if(manifest){
       notice('发现新版本 '+manifest.version)
       if(mode===2)void download(manifest)
     }
   }catch(reason){if(!automatic&&ticket===updates.current)notice(explain(reason))}
   finally{if(ticket===updates.current)stage('')}
 }
 const scheduledCheck=useRef(check)
 useEffect(()=>{scheduledCheck.current=check})
 useEffect(()=>{
   if(!data?.updates||!mode||data.checking)return
   const poll=()=>void scheduledCheck.current(true)
   const first=setTimeout(poll,5000)
   const hourly=setInterval(poll,3600000)
   return()=>{clearTimeout(first);clearInterval(hourly)}
 },[data?.updates,data?.checking,data?.root,mode])
 async function finish(installNow=false){
   if(closing.current)return
   if(lock.current){notice('正在刷新资料，请稍后退出。');return}
   closing.current=true
   cancel();setPaused(true);await queue.current
   try{await invoke('finish',installNow?{manifest:update,confirmed:true,channel}:{})}
   catch(reason){closing.current=false;setPaused(paused);notice(explain(reason));setInstall(false)}
 }
 useEffect(()=>{window.__liangClose=()=>guard(()=>{if(ready&&mode===2&&!defer)setInstall(true);else void finish()});return()=>{delete window.__liangClose}})
 useEffect(()=>{const handle=(event:KeyboardEvent)=>{if(document.querySelector('[role=dialog]'))return;if(event.key==='F5'){event.preventDefault();guard(rescan)}};window.addEventListener('keydown',handle);return()=>window.removeEventListener('keydown',handle)})
 const navigation=(next:Page)=>{if(next!==page)guard(()=>setPage(next))}
 const switchOwner=scope.account||data?.accounts[0]?.id||''
 const updatesPanel=!data?.updates?<section><Setting title="本地离线版" note="此版本未连接更新源。如需升级，请使用发布者提供的新版安装包。"><ShieldCheck/></Setting></section>:<section><Setting title="更新通道" note="正式版只接收稳定发布；测试版用于提前体验。切换后会清除待安装更新，且不会自动降级。"><select className="select" aria-label="更新通道" value={channel} onChange={event=>{const next=event.target.value==='beta'?'beta':'stable';cancel();setUpdate(null);setReady(false);setInstall(false);later(false);void prefer({updateChannel:next,lastCheck:0}).catch(()=>{})}}><option value="stable">正式版</option><option value="beta">测试版</option></select></Setting>{['手动检查','每日检查，下载前询问','自动下载，退出时询问安装'].map((title,index)=><Setting key={title} title={title}><button className="toggle" role="radio" aria-label={title} aria-checked={mode===index} onClick={()=>{cancel();setUpdate(null);setReady(false);void prefer({updateMode:index})}}/></Setting>)}<Setting title={state||(update?'发现'+(update.channel==='beta'?'测试版':'正式版')+' '+update.version:'检查新版')} note={update?.notes}>{state?<button className="btn" onClick={cancel}>取消</button>:<button className="primary" onClick={()=>ready?guard(()=>setInstall(true)):update?void download(update):void check()}>{ready?'退出并安装':update?'下载更新':'立即检查'}</button>}{ready&&!defer&&<button className="btn" onClick={()=>later(true)}>稍后安装</button>}</Setting></section>
 return <div className="layout"><aside className="rail"><div className="brand"><span aria-hidden="true"/><div>Liang <b>SC</b><small>MANAGER</small></div></div>
 {data&&<ScopePicker key={data.root} directory={directory} scope={page==='keys'?{account:switchOwner,profile:''}:scope} change={change} keys={page==='keys'}/>}
 <nav className="nav">{pages.map(([id,title,Icon])=><button key={id} aria-current={page===id} onClick={()=>navigation(id)}><Icon/>{title}{page===id&&<span/>}</button>)}</nav>
 <div className="rail-foot"><div className="index"><button title={paused?'继续读取录像':'暂停读取录像'} disabled={!remaining} onClick={()=>setPaused(value=>!value)}>{remaining?(paused?<Play/>:<Pause/>):<CheckCircle2/>}{remaining?(paused?'已暂停 · ':'解析中 · ')+remaining:'本地资料'}</button><button className="icon" disabled={loading} title="重新扫描 F5" onClick={()=>guard(rescan)}><RefreshCw className={loading?'spin':''}/></button></div>
 {data&&data.skipped>0&&<small title="已跳过不可访问的文件、链接或云端占位文件。请检查本地可用性和权限。">有 {data.skipped} 项无法读取</small>}
 {data&&<small>{data.accounts.length} 个账号 · {data.profiles.length} 位角色</small>}
 <nav className="nav"><button onClick={()=>guard(()=>showHistory(true))}><History/>备份与恢复</button><button aria-current={page==='settings'} onClick={()=>navigation('settings')}><Settings2/>设置{update&&<span/>}</button></nav></div></aside>
 <main>{error&&<div className="issue"><AlertCircle/>{error}<button className="btn" onClick={()=>void refresh().catch(()=>{})}>重试</button></div>}
 {!data&&!error&&<div className="loading"><LoaderCircle className="spin"/>正在识别本机账号…</div>}
 {data&&<div className="page" data-screen={page} key={page==='keys'?page+switchOwner+':'+editorVersion:page==='settings'?page:'library'}>
 {page==='keys'?<Keys data={data} account={switchOwner} invoke={invoke} refresh={refresh} notice={notice} dirty={setDirty}/>:page==='settings'?<Settings data={data} directory={directory} prefer={prefer} refresh={refresh} scan={scan} updates={updatesPanel} history={()=>showHistory(true)} notice={notice} scope={scope} onScope={change}/>:<Library data={data} account={scope.account} profile={scope.profile} invoke={invoke} refresh={refresh} notice={notice} page={page} navigate={setPage} history={()=>showHistory(true)} prefer={prefer}/>}
 </div>}
 </main>
 <WindowControls invoke={invoke} notice={notice}/>
 {pending&&<Modal title="快捷键还有未保存的改动" close={()=>setPending(undefined)}><p>继续将放弃这次修改。若要保留，请返回编辑器并按 Ctrl + S。</p><footer><button className="btn" onClick={()=>{resetEditor(value=>value+1);setDirty(false);setPending(undefined);pending()}}>放弃修改并继续</button><button className="primary" onClick={()=>setPending(undefined)}>返回编辑</button></footer></Modal>}
 {history&&<Recovery refresh={reloadEditor} notice={notice} close={()=>showHistory(false)}/>}
 {install&&<Modal title="退出并安装更新？" close={()=>setInstall(false)}><p>更新包已经下载。退出后会再次验证并交给 Windows 安装程序。</p><footer><button className="btn" onClick={()=>{later(true);setInstall(false)}}>稍后安装</button><button className="primary" onClick={()=>void finish(true)}>退出并安装</button></footer></Modal>}
 {note&&<button className="notice" role="status" onClick={()=>notice('')}>{note}<X/></button>}
 </div>
}
createRoot(document.getElementById('root')!).render(<App/>)
