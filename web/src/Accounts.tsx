import {useEffect,useMemo,useRef,useState,type ReactNode} from 'react'
import * as Popover from '@radix-ui/react-popover'
import {Check,ChevronDown,ChevronLeft,ChevronRight,Globe2,Search,X} from 'lucide-react'

export type Profile={id:string;account:string;region:string;label:string;player:string;count:number;tail:string;last:string}
export type Owner={id:string;label:string;current:string;tail:string;last:string;schemes:{name:string}[]}
export type Scope={account:string;profile:string}
type Entry={owner:Owner;roles:Profile[];regions:string[];hue:number}
type Directory={entries:Entry[];regions:string[];roleCount:number}
type Context={directory:Directory;scope:Scope;change:(scope:Scope)=>void}

export function useDirectory(accounts?:Owner[],profiles?:Profile[]):Directory{
  return useMemo(()=>{
    const groups=new Map<string,Profile[]>()
    const regions=new Set<string>()
    for(const role of profiles||[]){
      const rows=groups.get(role.account)||[]
      rows.push(role)
      groups.set(role.account,rows)
      regions.add(role.region)
    }
    const entries=(accounts||[]).map((owner,index)=>{
      const roles=groups.get(owner.id)||[]
      return {owner,roles,regions:[...new Set(roles.map(role=>role.region))],hue:(index+1)%5}
    })
    return {entries,regions:[...regions],roleCount:profiles?.length||0}
  },[accounts,profiles])
}

function avatar(name:string,hue:number){
  return <span aria-hidden="true" className={'avatar hue'+hue}>{name?Array.from(name)[0].toUpperCase():<Globe2/>}</span>
}

function useMatches(directory:Directory,current:string,query:string,region='',recorded=false){
  return useMemo(()=>{
    const words=query.trim().toLowerCase().split(/\s+/).filter(Boolean)
    const matches:Entry[]=[]
    for(const entry of directory.entries){
      let match=entry
      if(words.length||region||recorded){
        const ownerText=(entry.owner.label+' '+entry.owner.tail).toLowerCase()
        const roles=entry.roles.filter(role=>{
          if((region&&role.region!==region)||(recorded&&!role.count))return false
          if(!words.length)return true
          const text=[ownerText,role.label,role.player,role.region,role.tail].join(' ').toLowerCase()
          return words.every(word=>text.includes(word))
        })
        if(!roles.length&&(entry.roles.length||region||recorded||!words.every(word=>ownerText.includes(word))))continue
        match={...entry,roles,regions:[...new Set(roles.map(role=>role.region))]}
      }
      if(entry.owner.id===current)matches.unshift(match)
      else matches.push(match)
    }
    return matches
  },[directory,current,query,region,recorded])
}

function SearchBox({query,update,picker=false}:{query:string;update:(value:string)=>void;picker?:boolean}){
  const input=useRef<HTMLInputElement>(null)
  useEffect(()=>{
    if(picker)return
    const find=(event:KeyboardEvent)=>{
      if(!event.ctrlKey||event.altKey||event.key.toLowerCase()!=='f'||document.querySelector('[role=dialog]'))return
      event.preventDefault()
      input.current?.focus()
      input.current?.select()
    }
    window.addEventListener('keydown',find)
    return ()=>window.removeEventListener('keydown',find)
  },[picker])
  return <div className="accounts-search">
    <Search size={15}/>
    <input ref={input} aria-label="搜索账号或角色" placeholder="搜索名称、区服或尾号" value={query}
      onChange={event=>update(event.target.value)}
      onKeyDown={event=>{if(!picker&&event.key==='Escape'&&!event.nativeEvent.isComposing)update('')}}/>
    {query?<button className="icon" aria-label="清空账号搜索" onClick={()=>{update('');input.current?.focus()}}><X/></button>:!picker&&<span>Ctrl F</span>}
  </div>
}

function Pager({total,size,page,go,kind='账号'}:{total:number;size:number;page:number;go:(page:number)=>void;kind?:string}){
  const pages=Math.ceil(total/size)
  if(pages<=1)return null
  return <div className="accounts-pager">
    <button className="icon" disabled={!page} aria-label={'上一页'+kind} onClick={()=>go(page-1)}><ChevronLeft/></button>
    <span aria-live="polite">{page+1} / {pages}</span>
    <button className="icon" disabled={page+1===pages} aria-label={'下一页'+kind} onClick={()=>go(page+1)}><ChevronRight/></button>
  </div>
}

function Roles({items,selected,picker,render}:{items:Profile[];selected?:Profile;picker?:boolean;render:(role:Profile)=>ReactNode}){
  const [index,go]=useState(0)
  const size=picker?4:8
  const page=Math.min(index,Math.max(0,Math.ceil(items.length/size)-1))
  const ordered=useMemo(()=>selected&&items.includes(selected)?[selected,...items.filter(role=>role!==selected)]:items,[items,selected])
  return <>{ordered.slice(page*size,(page+1)*size).map(render)}<Pager total={items.length} size={size} page={page} go={go} kind="角色"/></>
}

function ScopeList({directory,scope,change,keys,selected}:Context&{keys:boolean;selected?:Profile}){
  const [query,setQuery]=useState('')
  const [index,go]=useState(0)
  const matches=useMatches(directory,scope.account,query)
  const size=keys?8:5
  const page=Math.min(index,Math.max(0,Math.ceil(matches.length/size)-1))
  const list=useRef<HTMLDivElement>(null)
  const move=(next:number)=>{go(next);list.current?.scrollTo(0,0)}
  return <>
    <div className="scope-heading"><strong>{keys?'选择账号':'选择账号或角色'}</strong><span>{keys?'同一账号各区服共用方案':matches.length+' 个账号'}</span></div>
    {directory.entries.length>0&&<SearchBox picker query={query} update={value=>{setQuery(value);move(0)}}/>}
    <div className="people-list" ref={list}>
      {!keys&&!query.trim()&&<button onClick={()=>change({account:'',profile:''})}>{avatar('',0)}<span><b>全部账号</b><small>浏览所有地区的录像和存档</small></span>{!scope.account&&<Check/>}</button>}
      {matches.slice(page*size,(page+1)*size).map(({owner,roles,regions,hue})=>{
        const current=owner.id===scope.account
        return <div key={owner.id} className="person">
          <button onClick={()=>change({account:owner.id,profile:''})} aria-current={current&&(keys||!selected)}>
            {avatar(owner.label,hue)}<span><b title={owner.label}>{owner.label} <em>···{owner.tail}</em></b>
            <small>{regions.join(' / ')||'暂无角色'}{keys?' · '+owner.schemes.length+' 套自定义':''}</small></span>{current&&(keys||!selected)&&<Check/>}
          </button>
          {!keys&&<Roles key={query} items={roles} picker selected={current?selected:undefined} render={role=>
            <button key={role.id} className="character" aria-current={selected===role} onClick={()=>change({account:owner.id,profile:role.id})}>
              <span><b title={role.label}>{role.region}　{role.label}</b><small>{role.count} 场录像 · 角色尾号 {role.tail}</small></span>{selected===role&&<Check/>}
            </button>}/>}
        </div>
      })}
      {!directory.entries.length?<p>在设置中选择包含 Accounts 的游戏文档目录。</p>:!matches.length&&<p role="status">没有匹配的账号或角色。</p>}
    </div>
    <Pager total={matches.length} size={size} page={page} go={move}/>
  </>
}

export function ScopePicker({directory,scope,change,keys}:Context&{keys:boolean}){
  const [open,setOpen]=useState(false)
  const entry=useMemo(()=>directory.entries.find(item=>item.owner.id===scope.account),[directory,scope.account])
  const selected=entry?.roles.find(role=>role.id===scope.profile)
  const owner=entry?.owner
  const name=(!keys&&selected?.label)||owner?.label||(directory.entries.length?'全部账号':'未找到账号')
  const detail=!owner?'本机资料':keys?owner.schemes.length+' 套自定义':selected?selected.region+' · '+selected.tail:entry?.regions.join(' / ')||'暂无角色'
  return <Popover.Root open={open} onOpenChange={setOpen}>
    <Popover.Trigger className="switcher" aria-label="切换账号与角色">{avatar(owner?name:'',entry?.hue||0)}<span title={name+' · '+detail}><b>{name}</b><small>{detail}</small></span><ChevronDown size={15}/></Popover.Trigger>
    <Popover.Portal><Popover.Content className="people" aria-label="选择本机资料" side="right" align="start" sideOffset={14} collisionPadding={12}>
      <ScopeList directory={directory} scope={scope} change={next=>{setOpen(false);change(next)}} keys={keys} selected={selected}/>
    </Popover.Content></Popover.Portal>
  </Popover.Root>
}

type Edit=(key:string,name:string)=>ReactNode
function AccountRow({entry,scope,change,edit,initialOpen}:{entry:Entry;scope:Scope;change:Context['change'];edit:Edit;initialOpen:boolean}){
  const {owner,roles,regions,hue}=entry
  const [expanded,setExpanded]=useState(initialOpen)
  const current=owner.id===scope.account
  const selected=current?roles.find(role=>role.id===scope.profile):undefined
  const grouped=useMemo(()=>[...roles].sort((left,right)=>regions.indexOf(left.region)-regions.indexOf(right.region)),[roles,regions])
  return <section className="account-card">
    <header>
      <button className="account-expand" disabled={!roles.length} aria-expanded={expanded&&!!roles.length} aria-label={(expanded?'收起':'展开')+'账号 '+owner.label} onClick={()=>setExpanded(value=>!value)}>
        <ChevronRight size={15}/>{avatar(owner.label,hue)}
        <span className="account-title"><strong title={owner.label}>{owner.label}</strong><small>账号尾号 {owner.tail}</small></span>
        {current&&<span className="account-active">当前账号</span>}
        <span className="account-summary" title={regions.join(' / ')}>{regions.join(' / ')||'暂无角色'}</span>
        {!!roles.length&&<small>{roles.length} 位角色</small>}
      </button>
      {edit(owner.id,owner.label)}
    </header>
    {expanded&&!!roles.length&&<div className="account-roles">
      <Roles key={selected?.id} items={grouped} selected={selected} render={role=>
        <div className="account-role" key={role.id}>
          <span className="role-region" title={role.region}>{role.region}</span>
          <span className="account-title"><strong title={role.label}>{role.label}</strong>
            <small>{role.player&&role.player!==role.label&&<span>游戏昵称 {role.player} · </span>}角色尾号 {role.tail} · {role.count} 场录像{role.last?' · 最近 '+role.last.slice(0,10):''}</small>
          </span>
          {selected===role?<span className="account-active">当前角色</span>:<button className="role-switch" aria-label={'切换到 '+role.region+' '+role.label} onClick={()=>change({account:owner.id,profile:role.id})}>切换</button>}
          {edit(owner.id+'/'+role.id,role.label)}
        </div>}/>
    </div>}
  </section>
}

export function AccountDirectory({directory,scope,change,edit,paths}:Context&{edit:Edit;paths:()=>void}){
  const [query,setQuery]=useState('')
  const [region,setRegion]=useState('')
  const [recorded,setRecorded]=useState(false)
  const [index,go]=useState(0)
  const list=useRef<HTMLDivElement>(null)
  const activeRegion=directory.regions.includes(region)?region:''
  useEffect(()=>{
    go(0)
    list.current?.scrollTo(0,0)
  },[scope.account,scope.profile])
  const matches=useMatches(directory,scope.account,query,activeRegion,recorded)
  const size=8
  const page=Math.min(index,Math.max(0,Math.ceil(matches.length/size)-1))
  const move=(next:number)=>{go(next);list.current?.scrollTo(0,0)}
  const filtered=Boolean(query.trim()||activeRegion||recorded)
  return <div className="account-directory">
    <div className="account-heading"><h2>账号与角色</h2><span>{directory.entries.length} 个账号 · {directory.roleCount} 位角色</span></div>
    <p>展开账号查看各区服角色。编辑名称只会更改本机显示，不影响游戏昵称。</p>
    {!directory.entries.length?<div><button className="btn" onClick={paths}>检查游戏文档位置 <ChevronRight/></button></div>:<>
      <div className="account-toolbar">
        <SearchBox query={query} update={value=>{setQuery(value);move(0)}}/>
        <select aria-label="按区服筛选" value={activeRegion} onChange={event=>{setRegion(event.target.value);move(0)}}>
          <option value="">全部区服</option>{directory.regions.map(value=><option key={value}>{value}</option>)}
        </select>
        <label><input type="checkbox" checked={recorded} onChange={event=>{setRecorded(event.target.checked);move(0)}}/>只看有录像</label>
      </div>
      <div className="account-results">
        <span role="status">{filtered?'匹配 '+matches.length+' 个账号':scope.account?'当前账号置顶 · 其余按最近录像排序':'按最近录像排序'}</span>
        {filtered&&<button onClick={()=>{setQuery('');setRegion('');setRecorded(false);move(0)}}>清除筛选</button>}
        <Pager total={matches.length} size={size} page={page} go={move}/>
      </div>
      <div className="account-list" ref={list} key={JSON.stringify([query,activeRegion,recorded,scope.account])}>
        {matches.slice(page*size,(page+1)*size).map((entry,position)=>
          <AccountRow key={entry.owner.id} entry={entry} edit={edit} change={change} scope={scope} initialOpen={filtered||position===0&&page===0}/>)}
        {!matches.length&&<p>没有匹配的账号或角色，试试其他名称或区服。</p>}
      </div>
    </>}
  </div>
}
