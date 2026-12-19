import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import * as Dialog from '@radix-ui/react-dialog'
import * as Menu from '@radix-ui/react-dropdown-menu'
import * as Popover from '@radix-ui/react-popover'
import { useVirtualizer } from '@tanstack/react-virtual'
import { Archive, ArrowLeft, ArrowUpRight, Check, CheckCircle2, ChevronDown, ChevronRight, CircleAlert,
  Clock3, CopyCheck, DatabaseBackup, Download, Files, Film, FolderInput, FolderOpen,
  History, Link2, LoaderCircle, Map as MapIcon, MapPin, MessageSquareText,
  Pencil, Play, RotateCcw, Search, ShieldCheck, SlidersHorizontal, Star, TriangleAlert, UserRound, X } from 'lucide-react'
import './library.css'

type Page = 'replays' | 'saves'
type Props = {
  data: any; account: string; profile: string; page: Page
  invoke: <T = any>(action: string, args?: Record<string, unknown>) => Promise<T>
  refresh: () => Promise<void>; notice: (message: string) => void; navigate: (page: Page) => void
  history: () => void; prefer: (changes: Record<string, unknown>) => Promise<void>
}
type Player = { name: string; clan?: string; profile?: string | null; team: string; race: string; result: string }
type Summary = {
  players?: Player[]; date?: string | null; map?: string | null; duration?: number | null; build?: string;
  error?: string; events_checked?: boolean; bank_status?: string; banks?: string[]
}
type Entry = { id: string; account: string; profile: string; kind: string; date: string; name: string;
  size: number; path: string; folder?: string; summary?: Summary | null }
type Mark = { star?: boolean; text?: string }
type Link = { replayId?: string; map?: string; excluded?: string[] }
type Snapshot = {
  root: string; replays: Entry[]; saves: Entry[]; profiles: { account: string; id: string; region: string; label: string }[]
  accounts: { id: string; label: string }[]
  prefs: { marks?: Record<string, Mark>; links?: Record<string, Link>; saveNames?: Record<string, string> }
}
type Candidate = { source: Entry; count: number; map: string }
type Row = { item: Entry; title: string; role: string; date: string; subtitle: string; terms: string; status: string;
  candidates: Candidate[]; ambiguous: number; mark?: Mark; confirmed?: Link; linkedSource?: Entry; alias?: string }
type Operation = 'rename' | 'move' | 'archive' | 'export' | 'backup' | 'play'
type Modal = { type: 'files'; action: Operation; rows: Row[] } | { type: 'name' | 'note' | 'link'; row: Row }
type Jump = { scope: string; page: Page; id: string; source?: string; wholeRole?: boolean }
type Indices = { roles: Map<string, string>; replays: Map<string, Entry>; choices: Map<string, Map<string, Candidate>>; count: Map<string, number> }
type Filters = { kind: string; race: string; span: string; sort: string }
const defaults: Filters = { kind: '', race: '', span: '', sort: '' }
const actions: Record<Operation, string> = {
  rename: '重命名录像', move: '移入子文件夹', archive: '移除并保留备份', export: '导出副本', backup: '备份存档', play: '用游戏打开录像',
}
const messages: Record<Operation, string> = {
  rename: '仅更改文件名，保留录像格式和原目录。遇到同名文件时停止。',
  move: '在每份录像原来的文件夹中新建或使用指定的子文件夹。确认副本后才移除原文件。',
  archive: '先备份并核验原件，再从游戏的录像目录移除。需要还原时，请打开“备份与恢复”。',
  export: '下一步选择保存副本的文件夹，不会移动或覆盖原件。',
  backup: '为下列文件保存当前版本，不修改游戏进度。需要还原时，请打开“备份与恢复”。',
  play: '将通过 Windows 文件关联启动游戏。若录像版本不兼容，请在游戏内核对版本或打开文件位置。',
}
let nextJump: Jump | undefined
const stem = (name: string) => name.replace(/\.SC2(?:Replay|Bank|Save)$/i, '')
const fold = (text: string) => text.trim().toLowerCase()
const titleOf = (record: Entry) => record.summary?.map?.trim() || stem(record.name)
const keyOf = (record: Entry, name = record.name) => [record.account, record.profile, fold(name).replace(/\.sc2bank$/, '')].join('\u0000')
const dateOf = (record: Entry) => record.summary?.date || record.date
const sameRole = (left: Entry, right: Entry) => Boolean(left.account && left.profile && left.account === right.account && left.profile === right.profile)
const canLink = (entry: Entry) => Boolean(entry.account && entry.profile && (entry.kind === '地图进度' || entry.kind === '角色进度'))
const mapSave = (entry: Entry) => canLink(entry) && entry.kind === '地图进度'
const matchingName = (entry: Entry, source: Entry) => sameRole(entry, source) && mapSave(entry) && (source.summary?.banks ?? []).some(name => keyOf(source, name) === keyOf(entry))
const cause = (error: unknown) => error instanceof Error ? error.message : String(error)
function bytes(value: number) {
  if (value < 1024) return value + ' B'
  return value < 1048576 ? (value / 1024).toFixed(1) + ' KB' : (value / 1048576).toFixed(1) + ' MB'
}
function duration(seconds?: number | null) {
  if (!seconds || !Number.isFinite(seconds)) return '—'
  const pad = (part: number) => String(Math.floor(part)).padStart(2, '0')
  return (seconds >= 3600 ? Math.floor(seconds / 3600) + ':' : '') + pad(seconds / 60 % 60) + ':' + pad(seconds % 60)
}
function catalog(data: Snapshot, replays: Entry[], saves: Entry[]): Indices {
  const owners = new Map(data.accounts.map(owner => [owner.id, owner.label]))
  const roles = new Map(data.profiles.map(role => {
    const owner = owners.get(role.account)
    return [role.account + '/' + role.id, [owner !== role.label ? owner : '', role.label, role.region].filter(Boolean).join(' · ')]
  }))
  const choices = new Map<string, Map<string, Candidate>>()
  const count = new Map<string, number>()
  for (const entry of saves) {
    if (!mapSave(entry)) continue
    const key = keyOf(entry)
    count.set(key, (count.get(key) ?? 0) + 1)
  }
  for (const source of replays) {
    const map = source.summary?.map?.trim()
    if (!map || !source.summary?.banks?.length) continue
    for (const key of new Set(source.summary.banks.map(name => keyOf(source, name)))) {
      if (!count.has(key)) continue
      const list = choices.get(key) ?? new Map<string, Candidate>()
      const existing = list.get(fold(map))
      if (existing) {
        existing.count++
        if (dateOf(source) > dateOf(existing.source)) existing.source = source
      } else list.set(fold(map), { source, map, count: 1 })
      choices.set(key, list)
    }
  }
  return { roles, choices, count, replays: new Map(replays.map(entry => [entry.id, entry])) }
}
function rowInfo(item: Entry, isReplay: boolean, prefs: Snapshot['prefs'], index: Indices, origin?: Entry): Row {
  const role = index.roles.get(item.account + '/' + item.profile) || (item.account ? '当前角色' : '本机共享')
  const mark = isReplay ? prefs.marks?.[item.id] : undefined
  const summary = item.summary
  const players = summary?.players || []
  const confirmed = canLink(item) ? prefs.links?.[item.id] : undefined
  const source = confirmed?.replayId ? index.replays.get(confirmed.replayId) : undefined
  let linkedSource: Entry | undefined
  if (confirmed?.map && source && sameRole(item, source)) {
    const currentMap = source.summary?.map
    if (!currentMap || fold(currentMap) === fold(confirmed.map)) linkedSource = source
  }
  const alias = isReplay ? undefined : prefs.saveNames?.[item.id]
  const canMatch = !isReplay && mapSave(item)
  const key = canMatch ? keyOf(item) : ''
  const candidates = [...(index.choices.get(key)?.values() ?? [])].filter(candidate => !confirmed?.excluded?.includes(fold(candidate.map)))
  const ambiguous = index.count.get(key) || 0
  const namedMap = confirmed?.map || (candidates.length === 1 ? candidates[0].map : '')
  const title = isReplay ? titleOf(item) : alias || namedMap || stem(item.name).replace(/([a-z])([A-Z])/g, '$1 $2')
  const date = dateOf(item)
  let status = item.kind
  if (isReplay) status = summary?.error ? '读取失败' : !summary ? '待解析' : item.kind
  else if (confirmed?.map) {
    if (!linkedSource) status = '来源缺失'
    else status = origin && origin.id !== linkedSource.id ? '待核对' : '已确认'
  } else if (candidates.length) status = candidates.length > 1 ? candidates.length + ' 张待核对' : '待核对'
  else if (ambiguous > 1) status = '同名进度'
  const playerNames = players.map(player => player.name).slice(0, 3).join(' · ')
  const subtitle = isReplay ? playerNames ? playerNames + (players.length > 3 ? ' 等 ' + players.length + ' 人' : '') : role :
    namedMap || alias ? stem(item.name) + ' · ' + role : role
  const terms = [title, subtitle, role, item.kind, item.name, item.date, date, status, mark?.text, confirmed?.map,
    ...candidates.map(choice => choice.map), ...players.flatMap(player => [player.name, player.clan, player.race, player.result])]
  return { item, title, role, date, status, subtitle, candidates, ambiguous, mark, confirmed, linkedSource, alias, terms: fold(terms.join(' ')) }
}
function sourceMatches(row: Row, source: Entry) {
  if (row.linkedSource?.id === source.id) return true
  const map = source.summary?.map?.trim()
  if (row.confirmed?.map && (!map || fold(row.confirmed.map) !== fold(map))) return false
  if (map && row.confirmed?.excluded?.includes(fold(map))) return false
  return matchingName(row.item, source)
}
function Panel({ title, message, children, close, busy }: {
  title: string; message: string; children: ReactNode; close: () => void; busy: boolean
}) {
  return <Dialog.Root open onOpenChange={open => { if (!open && !busy) close() }}><Dialog.Portal>
    <Dialog.Overlay className="lib-shade" /><Dialog.Content className="lib-modal" onPointerDownOutside={event => event.preventDefault()}>
      <div className="lib-flex"><Dialog.Title>{title}</Dialog.Title><span className="lib-fill" />
        <Dialog.Close disabled={busy} className="lib-icon" aria-label="关闭"><X size={17} /></Dialog.Close></div>
      <Dialog.Description>{message}</Dialog.Description>{children}
    </Dialog.Content></Dialog.Portal></Dialog.Root>
}
function FileReview({ rows, action, invoke, close, done }: {
  rows: Row[]; action: Operation; invoke: Props['invoke']; close: () => void; done: (operation: Operation) => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [name, setName] = useState(action === 'rename' ? stem(rows[0].item.name) : '')
  const [limit, setLimit] = useState(32)
  const named = action === 'move' || action === 'rename'
  const target = name.trim()
  const ids = rows.map(row => row.item.id)
  const size = rows.reduce((total, row) => total + row.item.size, 0)
  const invalid = named && (!target || /[\\/:"*?<>|]|\.$|\.sc2replay$/i.test(target) || (action === 'rename' && fold(target) === fold(stem(rows[0].item.name))))
  async function apply() {
    if (busy || invalid) return
    setBusy(true); setError('')
    try {
      if (action === 'play') await invoke('play', { id: ids[0], confirmed: true })
      else await invoke('fileAction', { ids, operation: action, target, confirmed: true })
      done(action)
    } catch (reason) { setError(cause(reason)); setBusy(false) }
  }
  return <Panel title={actions[action]} message={messages[action]} busy={busy} close={close}>
    {named && <label className="lib-edit">{action === 'rename' ? '新文件名（不含扩展名）' : '子文件夹名称'}
      <input value={name} onFocus={event => event.target.select()} onChange={event => setName(event.target.value)} maxLength={110} autoFocus disabled={busy} />
      {target && invalid && <small>请使用不同的名称，避免路径符号、末尾句点或扩展名。</small>}</label>}
    <div className="lib-review-total">{rows.length} 个文件 · {bytes(size)}</div>
    <div className="lib-review-list">{rows.slice(0, limit).map(({ item, role }) => <div key={item.id} className="lib-review-row">
      <b>{item.name}</b><small>{role} · {bytes(item.size)}</small><small>{item.path}</small>
      {named && !invalid && <span>→ {action === 'rename' ? target + '.SC2Replay' : target + '\\' + item.name}</span>}
    </div>)}{rows.length > limit && <button className="lib-link" onClick={() => setLimit(limit + 100)}>查看更多文件</button>}</div>
    {error && <p role="alert" className="lib-error">{error}</p>}
    <div className="lib-footer"><button className="lib-btn" disabled={busy} onClick={close}>取消</button>
      <button className={'lib-btn ' + (action === 'archive' ? 'lib-danger' : 'lib-primary')} onClick={apply} disabled={busy || invalid}>
        {busy && <LoaderCircle size={15} className="lib-spin" />}{action === 'play' ? '启动游戏' : action === 'export' ? '选择文件夹…' : action === 'backup' ? '备份 ' + rows.length + ' 个文件' : '确认' + actions[action]}
      </button></div>
  </Panel>
}
function EditText({ row, note, close, apply }: { row: Row; note: boolean; close: () => void; apply: (text: string) => Promise<void> }) {
  const [value, setValue] = useState(note ? row.mark?.text || '' : row.alias || '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit() {
    if (busy) return
    setBusy(true)
    try { await apply(value.trim()); close() } catch (reason) { setError(cause(reason)); setBusy(false) }
  }
  return <Panel title={note ? '编辑录像备注' : '给这份存档起名'} message={row.title + ' · 仅保存在管理器中，不修改游戏文件。留空可移除' + (note ? '备注。' : '自定名称。')} busy={busy} close={close}>
    {note ? <textarea maxLength={2000} autoFocus value={value} onChange={event => setValue(event.target.value)} placeholder="记下这局的打法或关键时刻…" rows={5} /> :
      <input maxLength={80} autoFocus value={value} onChange={event => setValue(event.target.value)} onKeyDown={event => { if (event.key === 'Enter' && !event.nativeEvent.isComposing) void submit() }} placeholder="例如：合作任务 · 主力角色进度" />}
    {error && <p className="lib-error" role="alert">{error}</p>}
    <div className="lib-footer"><button className="lib-btn" onClick={close} disabled={busy}>取消</button><button className="lib-btn lib-primary" onClick={submit} disabled={busy}>保存</button></div>
  </Panel>
}
function LinkMap({ row, replays, close, assign }: {row: Row; replays: Entry[]; close: () => void; assign: (source: Entry) => Promise<void>}) {
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [limit, setLimit] = useState(35)
  const choices = useMemo(() => {
    return replays.filter(item => {
      const map = item.summary?.map?.trim()
      if (!sameRole(item, row.item) || !map) return false
      return !query || fold([map, item.name, dateOf(item)].join(' ')).includes(fold(query))
    })
  }, [replays, query, row.item])
  const chosen = choices.find(entry => entry.id === selected)
  async function save() {
    if (busy || !chosen) return
    setBusy(true)
    try { await assign(chosen); close() } catch (reason) { setBusy(false); setError(cause(reason)) }
  }
  return <Panel title="指定这份进度所属的地图" message={'选择同一角色的一场录像作为来源。仅更改管理器内的标签，不会修改「' + row.item.name + '」。'} busy={busy} close={close}>
    <input type="text" value={query} onChange={event => { setQuery(event.target.value); setLimit(35) }} autoFocus placeholder="搜索录像中的地图或日期" />
    <div className="lib-review-list">{choices.slice(0, limit).map(item => <button key={item.id} title={item.path} className="lib-map-option" aria-pressed={selected === item.id} onClick={() => setSelected(item.id)}>
      <MapPin size={16} /><span><b>{titleOf(item)}</b><small>{dateOf(item)} · {item.name}</small></span>{selected === item.id && <Check size={16} />}
    </button>)}{choices.length > limit && <button className="lib-link" onClick={() => setLimit(limit + 70)}>显示更多录像</button>}
      {!choices.length && <p className="lib-quiet">未找到已解析的地图。可以先为存档起名，稍后再试。</p>}</div>
    {error && <p className="lib-error" role="alert">{error}</p>}
    <div className="lib-footer"><button className="lib-btn" onClick={close} disabled={busy}>取消</button><button className="lib-btn lib-primary" disabled={!chosen || busy} onClick={save}>确认地图</button></div>
  </Panel>
}
function FilterPicker({ isReplay, filters, change, clear }: {
  isReplay: boolean; filters: Filters; change: (value: Filters) => void; clear: () => void
}) {
  const by: [keyof Filters, string, string[]][] = [
    ['kind', '文件类型', isReplay ? ['多人对局', '战役', '其他录像'] : ['地图进度', '角色进度', '本机共享', '游戏存档', '游戏备份']],
    ['span', isReplay ? '对局时间（缺失时按文件时间）' : '修改时间', ['今天', '近 7 天', '近 30 天']],
    ['sort', '排序方式', ['最早在前', '名称排序', '文件大小']],
  ]
  if (isReplay) by.splice(1, 0, ['race', '对局包含种族', ['人族','虫族','星灵']])
  const active = Object.values(filters).filter(Boolean).length
  return <Popover.Root><Popover.Trigger className={'lib-btn' + (active ? ' lib-on' : '')}><SlidersHorizontal size={15} />筛选{active ? ' ' + active : ''}</Popover.Trigger>
    <Popover.Portal><Popover.Content className="lib-pop" sideOffset={7} collisionPadding={12} align="end">
      <div className="lib-flex"><b>筛选与排序</b><span className="lib-fill" /><button className="lib-link" onClick={clear}>重置</button></div>
      {by.map(([key, title, options]) => <div key={key} className="lib-filter-block"><small>{title}</small><div className="lib-wrap">
        {['',...options].map(option => <button key={option} aria-pressed={filters[key] === option} onClick={() => change({ ...filters, [key]:option })}>{option || (key === 'sort' ? '最新在前' : '全部')}</button>)}
      </div></div>)}
      <Popover.Close className="lib-btn">完成</Popover.Close>
    </Popover.Content></Popover.Portal>
  </Popover.Root>
}
function Commands({ rows, start, compare, checking }: { rows: Row[]; start: (action: Operation, rows: Row[]) => void; compare: () => void; checking: boolean }) {
  return <Menu.Root><Menu.Trigger className="lib-btn"><Files size={15} />整理录像<ChevronDown size={13} /></Menu.Trigger>
    <Menu.Portal><Menu.Content className="lib-pop lib-menu" sideOffset={7} align="end" collisionPadding={10}>
      <Menu.Label>{rows.length ? '将处理 ' + rows.length + ' 份录像' : '请先选择录像'}</Menu.Label>
      {([['rename', Pencil], ['move', FolderInput], ['export', Download], ['archive', Archive]] as const).map(([action, Icon]) => <Menu.Item key={action} disabled={!rows.length || (action === 'rename' && rows.length !== 1)} onSelect={() => start(action, rows)}>
        <Icon size={15} />{actions[action]}</Menu.Item>)}
      <Menu.Separator /><Menu.Item onSelect={compare} disabled={checking}><CopyCheck size={15} />按内容查找重复录像</Menu.Item>
    </Menu.Content></Menu.Portal>
  </Menu.Root>
}

function Results({ rows, replay, selected, focus, pick, toggle, selectAll, open, reset, duplicates }: {
  rows: Row[]; replay: boolean; selected: Set<string>; focus?: Row; pick:(item:Row)=>void; toggle:(item:Row,range:boolean)=>void;
  selectAll:()=>void; open:(item:Row)=>void; reset:()=>void; duplicates: Set<string>
}) {
  const scroll = useRef<HTMLDivElement>(null)
  const position = rows.findIndex(row => row.item.id === focus?.item.id)
  const virtual = useVirtualizer({ count:rows.length, getScrollElement:()=>scroll.current, estimateSize:()=>66, overscan:8 })
  const full = Boolean(rows.length) && rows.every(row => selected.has(row.item.id))
  useEffect(() => { if (position >= 0) virtual.scrollToIndex(position, {align:'auto'}) }, [focus?.item.id])
  return <section className="lib-panel lib-results">
    <div className="lib-cols lib-columns"><button className="lib-tick" aria-label={full?'取消全选':'全选筛选结果'} role="checkbox" aria-checked={full || (selected.size ? 'mixed':false)} disabled={!rows.length} onClick={selectAll}>
      {full ? <Check size={13}/> : selected.size ? '−' : ''}</button>
      <span>{replay?'地图与玩家':'存档与角色'}</span><span>{replay?'时长':'类别'}</span><span>{replay?'对局时间':'修改时间'}</span>
    </div>
    <div className="lib-scroll" tabIndex={0} ref={scroll} role="listbox" aria-label={replay?'录像列表':'存档列表'} aria-multiselectable aria-activedescendant={position >= 0 ? 'lib-index-'+position : undefined}
      onKeyDown={event => {
        if (!rows.length || event.target !== event.currentTarget) return
        const targets: Record<string,number> = {ArrowUp:position-1,ArrowDown:position+1,Home:0,End:rows.length-1,PageUp:position-6,PageDown:position+6}
        if (Object.hasOwn(targets,event.key)) {
          event.preventDefault();const index = Math.max(0,Math.min(rows.length-1,targets[event.key]));const target = rows[index]
          if (event.shiftKey) toggle(target,true); else pick(target)
          virtual.scrollToIndex(index,{align:'auto'})
        } else if (event.key === ' ' && focus) { event.preventDefault();toggle(focus,false) }
        else if (event.key === 'Enter' && focus) { event.preventDefault();open(focus) }
        else if ((event.ctrlKey || event.metaKey) && event.code==='KeyA') {event.preventDefault();selectAll()}
      }}>
      {rows.length ? <div className="lib-track" style={{height:virtual.getTotalSize()}}>{virtual.getVirtualItems().map(slot=>{
        const row=rows[slot.index];const {item}=row;const checked=selected.has(item.id);const current=focus?.item.id===item.id
        return <div key={item.id} id={'lib-index-'+slot.index} className={'lib-cols lib-row'+(current?' chosen':'')+(checked?' checked':'')} role="option" aria-selected={checked||(!selected.size&&current)} style={{transform:'translateY('+slot.start+'px)'}}
          onClick={event=>{if(event.shiftKey||event.metaKey||event.ctrlKey)toggle(row,event.shiftKey);else pick(row);scroll.current?.focus({preventScroll:true})}}
          onDoubleClick={()=>open(row)}>
          <button className="lib-tick" role="checkbox" tabIndex={-1} aria-label={'选择 '+row.title} aria-checked={checked} onDoubleClick={event=>event.stopPropagation()} onClick={event=>{event.stopPropagation();toggle(row,event.shiftKey);scroll.current?.focus({preventScroll:true})}}>{checked&&<Check size={13}/>}</button>
          <div className="lib-label"><span className="lib-titleline"><b title={row.title}>{row.title}</b>
            {row.mark?.star&&<Star size={13} className="lib-star" fill="currentColor"/>}
            {row.mark?.text&&<MessageSquareText size={13} aria-label="有备注"/>}
            {duplicates.has(item.id)&&<span className="lib-tag amber">重复</span>}
            {!replay&&!row.confirmed?.map&&row.ambiguous>1&&<span className="lib-tag amber">同名</span>}
            {item.summary?.error&&<CircleAlert size={14} className="lib-error" aria-label="解析失败"/>}
          </span><small title={row.subtitle}>{row.subtitle}</small></div>
          {replay?<span className="lib-value">{duration(item.summary?.duration)}</span>:<span className={'lib-value'+(row.status==='已确认'?' lib-ok':'')} title={row.status}>{row.status}</span>}
          <div className="lib-label lib-date"><span>{row.date.slice(0,10)}</span><small>{replay&&!item.summary?.date?'文件 ':''}{row.date.slice(11,16)}</small></div>
        </div>
      })}</div>:<div className="lib-empty"><Search size={24}/><b>没有匹配的{replay?'录像':'存档'}</b><button className="lib-link" onClick={reset}>查看当前范围的全部文件</button></div>}
    </div>
  </section>
}
function ReplayInfo({ row, matches, show, star, note, play }: {
  row:Row;matches:Row[];show:(id?:string)=>void;star:()=>void;note:()=>void;play:()=>void
}) {
  const info=row.item.summary
  const players=info?.players??[]
  const names=info?.banks??[]
  const status=info?.error || info?.bank_status || (!info?.events_checked?'正在等待解析录像中的存档线索。':!names.length?'这局录像没有提供可匹配的存档名。':'此角色下没有可推荐的同名地图进度。')
  return <>
    <div className="lib-flex lib-hero"><span className="lib-emblem"><Film size={22}/></span><div className="lib-label"><h2>{row.title}</h2><small>{row.item.kind} · {duration(info?.duration)}</small></div>
      <button aria-pressed={Boolean(row.mark?.star)} aria-label={row.mark?.star?'取消收藏':'收藏这局'} className={'lib-icon'+(row.mark?.star?' lib-star':'')} title={row.mark?.star?'取消收藏':'收藏这局'} onClick={star}><Star size={18} fill={row.mark?.star?'currentColor':'none'}/></button></div>
    <div className="lib-line"><Clock3 size={14}/>{info?.date?'对局 ':'文件修改 '}{row.date}</div>
    <div className="lib-line"><UserRound size={14}/>{row.role}</div>
    <button className="lib-btn lib-primary lib-wide" onClick={play}><Play size={15} fill="currentColor"/>用游戏打开</button>
    <section className="lib-block"><div className="lib-flex"><b>对局玩家</b><span className="lib-fill"/><small>{info?.build?'版本 '+info.build:row.status}</small></div>
      {players.length?players.map((player,idx)=><div className="lib-player" key={idx}>
        <span className={'lib-race race-'+player.race}>{player.race||'未知'}</span>
        <span className="lib-name" title={[player.clan,player.name].filter(Boolean).join(' ')}>{player.clan?'['+player.clan+'] ':''}{player.name}{player.profile===row.item.profile?'（我）':''}</span>
        <small>{player.team&&player.team!=='未知'?'队 '+player.team:'—'}</small><span className={player.result==='胜利'?'lib-ok':player.result==='失败'?'lib-error':'lib-fade'}>{player.result||'未知'}</span>
      </div>):<small>{info?.error||(!info?'正在读取对局信息…':'这份录像未记录玩家列表。')}</small>}
    </section>
    <section className="lib-block"><div className="lib-flex"><b>地图存档</b><span className="lib-fill"/>{matches.length>0&&<button className="lib-link" onClick={()=>show()}>查看 {matches.length} 份<ChevronRight size={14}/></button>}</div>
      {matches.length ? <>{matches.slice(0,3).map(match=><button className="lib-ref" key={match.item.id} onClick={()=>show(match.item.id)}>
        <span className="lib-label"><b>{match.alias||stem(match.item.name)}</b><small>{match.linkedSource?.id===row.item.id?'已确认':match.ambiguous>1?'同名，待核对':'候选文件'} · {match.item.folder && match.item.folder+' · '}{match.item.date}</small></span><ChevronRight size={15}/></button>)}
        {(info?.bank_status || !names.length) && <small>{status}</small>}
        <small>候选仅依据此角色的同名地图进度，请核对文件位置。</small></> : <small>{status}</small>}
      {!matches.length&&<button className="lib-link" onClick={()=>show()}>浏览此角色的存档<ArrowUpRight size={14}/></button>}
    </section>
    <section className="lib-block"><div className="lib-flex"><b>备注</b><span className="lib-fill"/><button className="lib-link" onClick={note}><Pencil size={13}/>{row.mark?.text?'编辑备注':'添加备注'}</button></div>{row.mark?.text&&<p>{row.mark.text}</p>}</section>
  </>
}
function SaveInfo({ row, rename, chooseMap, confirm, exclude, clear, show, backup, origin }: {
  row: Row; rename:()=>void; chooseMap:()=>void; confirm:(source:Entry)=>void; exclude:(map:string)=>void;
  clear:(all:boolean)=>void; show:(id:string)=>void; backup:()=>void; origin?:Entry
}) {
  const { item, confirmed, candidates, linkedSource } = row
  const [limit,setLimit] = useState(4)
  const excluded=confirmed?.excluded||[]
  const status: Record<string, string> = {
    游戏存档: '这是游戏保存的完整进度，可在游戏内读取。',
    游戏备份: '这是游戏留下的历史副本，不参与地图推断。',
    本机共享: '这份进度在共享目录中，不属于某个账号。',
    角色进度: '这份进度保存在角色的 Banks 根目录，仅支持手动选择地图。',
    地图进度: '从同一角色的录像中查找记录过这个存档名的地图。',
  }
  return <>
    <div className="lib-flex lib-hero"><span className="lib-emblem"><MapIcon size={22}/></span><div className="lib-label"><h2>{row.title}</h2><small>{item.kind} · {bytes(item.size)}</small></div>
      <button className="lib-icon" title="给存档起名" aria-label="给存档起名" onClick={rename}><Pencil size={16}/></button></div>
    <div className="lib-line"><UserRound size={14}/>{row.role}</div><div className="lib-line"><Clock3 size={14}/>修改于 {item.date}</div>
    <button className="lib-btn lib-primary lib-wide" onClick={backup}><DatabaseBackup size={16}/>备份这份存档</button>
    <section className="lib-block"><div className="lib-flex"><b>{canLink(item)?'属于哪张地图？':'这是什么文件？'}</b></div>
      {mapSave(item) && item.folder && <small title={item.path}>存档分组 · {item.folder}</small>}
      {mapSave(item) && row.ambiguous>1 && <div className="lib-warning"><TriangleAlert size={16}/><span>此角色有 {row.ambiguous} 份同名进度，分别保存在不同目录。请核对修改时间和文件位置。</span></div>}
      {confirmed?.map ? <>
        {!linkedSource ? <div className="lib-warning"><TriangleAlert size={16}/><span>「{confirmed.map}」的来源录像缺失或地图已变化。请重新选择来源录像或撤销确认。</span></div> : <>
          {origin && linkedSource.id!==origin.id ?
            <div className="lib-warning"><TriangleAlert size={16}/><span>本局仅匹配到同名进度。手动确认的来源是另一场录像。</span></div> :
            <div className="lib-confirmed"><CheckCircle2 size={15}/><b>已确认 · {confirmed.map}</b></div>}
          <button className="lib-ref" title={linkedSource.path} onClick={()=>show(linkedSource.id)}><span className="lib-label"><b>查看来源录像</b><small>{dateOf(linkedSource)} · {stem(linkedSource.name)}</small></span><ChevronRight size={15}/></button>
        </>}
        <button className="lib-link" onClick={()=>clear(false)}><RotateCcw size={14}/>撤销这次确认</button>
      </> : <>
        <small>{status[item.kind] || item.kind}</small>
        {mapSave(item)&&!candidates.length&&<small>暂无匹配。你可以先给这份存档起名。</small>}
        {candidates.length>1&&<small>有 {candidates.length} 张地图使用了同一存档名，需逐一核对。</small>}
        {candidates.slice(0,limit).map(candidate=>{
          const source = origin?.summary?.map && fold(origin.summary.map)===fold(candidate.map) && matchingName(item,origin) ? origin : candidate.source
          return <div className="lib-candidate" key={candidate.map}>
            <button className="lib-ref" title={source.path} onClick={()=>show(source.id)}><span className="lib-label"><b>{candidate.map}</b><small>{candidate.count} 场录像 · 来源 {dateOf(source)}</small><small>{source.name}</small></span><ArrowUpRight size={14}/></button>
            <div className="lib-flex"><button className="lib-link" onClick={()=>confirm(source)}><Check size={14}/>确认这张地图</button><span className="lib-fill"/><button className="lib-link lib-muted" onClick={()=>exclude(candidate.map)}>排除此地图</button></div>
          </div>
        })}
        {candidates.length>limit&&<button className="lib-link" onClick={()=>setLimit(limit+10)}>查看其他候选</button>}
      </>}
      {canLink(item)&&<button className="lib-link" onClick={chooseMap}><Link2 size={14}/>{confirmed?.map?'重新选择来源录像':'从录像中选择地图'}</button>}
      {!!excluded.length && <button className="lib-link lib-muted" onClick={()=>clear(true)}>重新显示已排除的 {excluded.length} 张地图</button>}
      {canLink(item)&&<small>标记和起名只影响本机显示。</small>}
    </section>
    <div className="lib-tip"><ShieldCheck size={15}/><small>备份后可在“备份与恢复”中选择之前的版本。</small></div>
  </>
}
function inPeriod(date:string, span:string) {
  if(!span) return true
  const start = new Date();start.setHours(0,0,0,0)
  const days=span==='今天'?1:span==='近 7 天'?7:30
  start.setDate(start.getDate()-days+1)
  const stamp=Date.parse(date.replace(' ','T'))
  return Number.isFinite(stamp)&&stamp>=start.getTime()&&stamp<=Date.now()
}
export default function Library(props: Props) {
  const scope = [props.data.root, props.account, props.profile].join('\u0000')
  return <Workspace key={scope+'\u0000'+props.page} {...props} scope={scope} />
}
function Workspace({ data, scope, account, profile, page, invoke, refresh, notice, navigate, history, prefer }:Props & {scope:string}) {
  const snapshot: Snapshot = data
  const replay = page==='replays'
  const [initial] = useState(()=>nextJump?.page===page&&nextJump.scope===scope?nextJump:undefined)
  useEffect(()=>{nextJump=undefined},[])
  const [origin,setOrigin]=useState(initial?.source||'')
  const [query,setQuery]=useState('')
  const [category,setCategory]=useState('全部')
  const [filters,setFilters]=useState<Filters>(defaults)
  const [focusId,setFocus]=useState(initial?.id||'')
  const [selected,setSelected]=useState(new Set<string>())
  const [modal,setModal]=useState<Modal>()
  const [checking,setChecking]=useState(false)
  const [duplicates,setDuplicates]=useState(new Set<string>())
  const [checked,setChecked]=useState(false)
  const anchor=useRef('')
  const search=useRef<HTMLInputElement>(null)
  const pending=useRef(false)
  const prefs=snapshot.prefs??{}
  const base=useMemo(()=>{
    const selectedRole=(item:Entry)=>(!account||item.account===account)&&(!profile||item.profile===profile)
    const replays=snapshot.replays.filter(selectedRole)
    const saves=snapshot.saves.filter(item=>!item.account||selectedRole(item))
    const index=catalog(snapshot,replays,saves)
    return {replays,saves,index}
  },[snapshot.replays,snapshot.saves,snapshot.accounts,snapshot.profiles,account,profile])
  const source=base.index.replays.get(origin)
  const clueSource=initial?.wholeRole ? undefined : source
  const saveRows=useMemo(()=>base.saves.map(item=>rowInfo(item,false,prefs,base.index,clueSource)),[base,prefs.links,prefs.saveNames,clueSource])
  const replayRows=useMemo(()=>new WeakMap<Entry,Row>(),[snapshot.accounts,snapshot.profiles])
  const library=useMemo(()=>{
    if(!replay)return saveRows
    return base.replays.map(item=>{
      const cached=replayRows.get(item)
      const mark=prefs.marks?.[item.id]
      if(cached&&cached.mark?.star===mark?.star&&cached.mark?.text===mark?.text)return cached
      const row=rowInfo(item,true,prefs,base.index)
      replayRows.set(item,row)
      return row
    })
  },[replay,base,prefs.marks,saveRows,replayRows])
  const results=useMemo(()=>{
    const terms=fold(query).split(/\s+/).filter(Boolean)
    const records=library.filter(row=>{
      const item=row.item
      if (source&&!(initial?.wholeRole?sameRole(item,source):sourceMatches(row,source)))return false
      if (category==='收藏'&&!row.mark?.star || category==='有备注'&&!row.mark?.text || category==='重复'&&!duplicates.has(item.id))return false
      if (category==='地图进度'&&!mapSave(item)||category==='游戏存档'&&item.kind!=='游戏存档'||category==='备份'&&item.kind!=='游戏备份'||category==='共享'&&item.account)return false
      if (filters.kind&&filters.kind!==item.kind||filters.race&&!item.summary?.players?.some(player=>player.race===filters.race))return false
      if (!inPeriod(row.date,filters.span)) return false
      return terms.every(term=>row.terms.includes(term))
    })
    return records.sort((left,right)=>filters.sort==='名称排序'?left.title.localeCompare(right.title,'zh-CN'):filters.sort==='文件大小'?right.item.size-left.item.size:
      (left.date<right.date?-1:left.date>right.date?1:0)*(filters.sort==='最早在前'?1:-1))
  },[library,category,query,filters,duplicates,source,initial?.wholeRole])
  const focus=results.find(row=>row.item.id===focusId)??results[0]
  const matches=useMemo(()=>replay&&focus?saveRows.filter(row=>sourceMatches(row,focus.item)):[],[saveRows,replay,focus])
  const chosen=selected.size?results.filter(row=>selected.has(row.item.id)):[]
  const operations=chosen.length?chosen:focus?[focus]:[]
  const tabs=replay?['全部','收藏','有备注',...(checked?['重复']:[])]:['全部','地图进度','游戏存档','备份','共享']
  const clearSelection=()=>{setSelected(new Set());anchor.current=''}
  const reset=()=>{clearSelection();setFilters(defaults);setQuery('');setCategory('全部');setOrigin('')}
  function pick(row:Row){setFocus(row.item.id);anchor.current=row.item.id}
  function toggle(row:Row,range:boolean){
    const next=new Set(selected)
    const from=results.findIndex(item=>item.item.id===(anchor.current||focus?.item.id))
    const to=results.indexOf(row)
    if(range&&from>=0&&to>=0)results.slice(Math.min(from,to),Math.max(from,to)+1).forEach(item=>next.add(item.item.id))
    else {anchor.current=row.item.id;if(next.has(row.item.id))next.delete(row.item.id);else next.add(row.item.id)}
    setSelected(next);setFocus(row.item.id)
  }
  function jump(page:Page,id:string,source?:string,wholeRole=false){nextJump={page,id,source,scope,wholeRole};navigate(page)}
  function openFiles(action:Operation,rows:Row[]){
    if(!rows.length||pending.current)return
    if(rows.length>(action==='move'?1000:2000)){notice('本次文件过多，请分批选择。');return}
    if((action==='move'||action==='export')&&rows.reduce((sum,row)=>sum+row.item.size,0)>512*1048576){notice('每次最多处理 512 MiB，请分批选择。');return}
    setModal({type:'files',action,rows})
  }
  async function completed(operation:Operation){
    setModal(undefined)
    if(operation==='play'){notice('已向游戏发送打开请求。');return}
    clearSelection();setDuplicates(new Set());setChecked(false)
    if(category==='重复')setCategory('全部')
    const total=modal?.type==='files'?modal.rows.length:0
    try {await refresh();notice(actions[operation]+'已完成 · '+total+' 个文件')}
    catch(reason){notice('操作已完成，刷新失败：'+cause(reason))}
  }
  async function compare(){
    if(checking)return
    const subset=chosen.length?chosen:category==='重复'?library:results
    if(subset.length<2){notice('至少需要两份录像才能查重。');return}
    setChecking(true)
    try {
      const ids=await invoke<string[]>('duplicates',{ids:subset.map(row=>row.item.id)})
      setDuplicates(new Set(ids));setChecked(true);clearSelection()
      if(ids.length)setCategory('重复');else if(category==='重复')setCategory('全部')
      notice('已核对 '+subset.length+' 份录像，'+(ids.length?ids.length+' 份存在相同副本。':'内容均不重复。'))
    }catch(reason){notice(cause(reason))}finally{setChecking(false)}
  }
  async function savePrefs(changes:Record<string,unknown>){
    if(pending.current)throw new Error('正在保存上次修改，请稍后重试。')
    pending.current=true
    try {await prefer(changes)}finally{pending.current=false}
  }
  const report=(task:Promise<void>)=>void task.catch(reason=>notice(cause(reason)))
  async function mark(row:Row,patch:Partial<Mark>){
    const marks={...prefs.marks};const next={...marks[row.item.id],...patch}
    if(next.text||next.star)marks[row.item.id]=next;else delete marks[row.item.id]
    await savePrefs({marks})
  }
  async function nameSave(row:Row,text:string){
    const saveNames={...prefs.saveNames};if(text)saveNames[row.item.id]=text;else delete saveNames[row.item.id]
    await savePrefs({saveNames})
  }
  async function link(row:Row,patch:Link){
    const links={...prefs.links};const value={...links[row.item.id],...patch}
    if(value.map||value.excluded?.length)links[row.item.id]=value;else delete links[row.item.id]
    await savePrefs({links})
  }
  async function assign(row:Row,source:Entry){
    const map=source.summary?.map?.trim()
    if(!map||!sameRole(row.item,source)||!canLink(row.item)) throw new Error('请选择同一角色下的地图录像。')
    await link(row,{map,replayId:source.id,excluded:row.confirmed?.excluded?.filter(name=>name!==fold(map))})
    notice('已标记为「'+map+'」的进度。')
  }
  async function reveal(row:Row){try {await invoke('reveal',{id:row.item.id})}catch(reason){notice(cause(reason))}}
  useEffect(()=>{
    const handler=(event:KeyboardEvent)=>{
      if(modal || document.querySelector('[role="dialog"],[role="menu"]'))return
      if((event.ctrlKey||event.metaKey)&&event.code==='KeyF'){event.preventDefault();search.current?.select()}
      if(event.key==='Escape')clearSelection()
    }
    window.addEventListener('keydown',handler);return()=>window.removeEventListener('keydown',handler)
  },[modal])
  const close=()=>setModal(undefined)
  return <div className="library">
    <div className="lib-top"><h1>{replay?'录像':'存档'}</h1><small>{results.length.toLocaleString()} 份</small><span className="lib-fill"/>
      {replay&&<button className="lib-link lib-muted" disabled={checking} onClick={compare} title={chosen.length?'检查选中的录像':'检查筛选后的全部录像'}>{checking?<LoaderCircle className="lib-spin" size={15}/>:<CopyCheck size={15}/>}{checking?'正在查重':'查找重复'}</button>}
      <button className="lib-btn" onClick={history}><History size={15}/>备份与恢复</button>
    </div>
    <div className="lib-tools"><label className="lib-search"><Search size={16}/><input ref={search} aria-label={replay?'搜索录像':'搜索存档'} placeholder={replay?'搜索地图、玩家、文件名或备注':'搜索地图、存档名或角色'} value={query} onChange={event=>{clearSelection();setQuery(event.target.value)}}/>
      {query&&<button className="lib-icon" aria-label="清除搜索" onClick={()=>{clearSelection();setQuery('')}}><X size={14}/></button>}</label>
      <FilterPicker isReplay={replay} filters={filters} change={value=>{clearSelection();setFilters(value)}} clear={()=>{clearSelection();setFilters(defaults)}}/>
      {chosen.length>0&&<button className="lib-link" onClick={clearSelection}>已选 {chosen.length} 份 <X size={13}/></button>}
      {replay?<Commands rows={operations} start={openFiles} compare={compare} checking={checking}/>:<button className="lib-btn" disabled={!operations.length} onClick={()=>openFiles('backup',operations)}><DatabaseBackup size={15}/>{operations.length?'备份 '+operations.length+' 份存档':'备份存档'}</button>}
    </div>
    {source?<div className="lib-source"><button className="lib-link" onClick={()=>jump('replays',source.id)}><ArrowLeft size={14}/>返回录像</button><b>「{titleOf(source)}」{initial?.wholeRole?' · 此角色的所有存档':'的存档线索'}</b><span className="lib-fill"/><button className="lib-link" onClick={reset}>查看全部存档</button></div>:
      <div className="lib-tabs">{tabs.map(tab=><button key={tab} aria-pressed={category===tab} onClick={()=>{clearSelection();setCategory(tab);setFilters(previous=>({...previous,kind:''}))}}>{tab}{tab==='重复'?' '+duplicates.size:''}</button>)}
        <span className="lib-fill"/>{(query||filters.kind||filters.race||filters.span||filters.sort)&&<button className="lib-link" onClick={reset}><RotateCcw size={13}/>清除筛选</button>}
      </div>}
    <div className="lib-main">
      <Results {...{rows:results,replay,selected,focus,pick,toggle,duplicates,reset}} open={row=>replay?openFiles('play',[row]):void reveal(row)}
        selectAll={()=>setSelected(chosen.length===results.length?new Set():new Set(results.map(row=>row.item.id)))}/>
      <aside className="lib-panel lib-aside" key={focus?.item.id||'none'}>
        {!focus?<div className="lib-empty"><MapIcon size={23}/><b>选择{replay?'一场录像':'一份存档'}查看详情</b></div>:<>
          <div className="lib-content">
            {replay?<ReplayInfo row={focus} matches={matches} play={()=>openFiles('play',[focus])} star={()=>report(mark(focus,{star:!focus.mark?.star}))}
              note={()=>setModal({type:'note',row:focus})} show={id=>jump('saves',id||'',focus.item.id,!matches.length)}/>:
              <SaveInfo row={focus} rename={()=>setModal({type:'name',row:focus})} chooseMap={()=>setModal({type:'link',row:focus})}
                origin={clueSource}
                confirm={entry=>report(assign(focus,entry))} exclude={map=>report(link(focus,{excluded:[...new Set([...(focus.confirmed?.excluded||[]),fold(map)])]}))}
                clear={excluded=>report(link(focus,excluded?{excluded:[]}:{map:undefined,replayId:undefined}))} show={id=>jump('replays',id)} backup={()=>openFiles('backup',[focus])}/>}
          </div>
          <div className="lib-file"><span className="lib-label"><b title={focus.item.path}>{focus.item.name}</b><small>{bytes(focus.item.size)} · {focus.item.date}</small></span>
            <button className="lib-icon" title="在文件夹中显示" aria-label="在文件夹中显示" onClick={()=>void reveal(focus)}><FolderOpen size={17}/></button></div>
        </>}
      </aside>
    </div>
    {modal?.type==='files'&&<FileReview rows={modal.rows} action={modal.action} invoke={invoke} done={completed} close={close}/>}
    {modal?.type==='name'&&<EditText row={modal.row} note={false} apply={text=>nameSave(modal.row,text)} close={close}/>}
    {modal?.type==='note'&&<EditText row={modal.row} note apply={text=>mark(modal.row,{text})} close={close}/>}
    {modal?.type==='link'&&<LinkMap row={modal.row} replays={base.replays} assign={item=>assign(modal.row,item)} close={close}/>}
  </div>
}
