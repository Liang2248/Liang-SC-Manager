import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import * as Dialog from '@radix-ui/react-dialog'
import * as Menu from '@radix-ui/react-dropdown-menu'
import { useVirtualizer } from '@tanstack/react-virtual'
import {
  ArrowLeftRight, ArrowRight, ArrowRightLeft, Check, CheckCircle2, ChevronDown,
  CircleAlert, CircleHelp, Copy, Crosshair, Ellipsis, FileDown, FileInput, FolderInput, Grid3X3,
  History, KeyRound, Keyboard, Layers3, LoaderCircle, Mouse, Pencil, Plus, Redo2,
  RotateCcw, Save, Search, Sparkles, Star, Trash2,
  TriangleAlert, Undo2, Unlink2, X, Zap,
} from 'lucide-react'
import './keys.css'

type Props = {
  data: {
    accounts: { id: string; label: string; current: string; schemes: { name: string }[] }[]
    presets: { id: string; name: string; description: string }[]
  }
  account: string
  invoke: <T = any>(action: string, args?: Record<string, unknown>) => Promise<T>
  refresh: () => Promise<void>
  notice: (message: string) => void
  dirty: (value: boolean) => void
}
type Owner = Props['data']['accounts'][number]
type Preset = Props['data']['presets'][number]
type Source = { name: string; preset: string }
type Command = {
  id: string; name: string; group: string; section: string; keys: string[]; base: string[];
  custom: boolean; known?: boolean; slot?: string | null
}
type Model = { commands: Command[]; hash: string; preset: string }
type Changes = Record<string, string[] | null>
type Operation = 'rename' | 'move' | 'copy' | 'delete' | 'default' | 'import' | 'export'
type Action = Operation | 'save' | 'saveAs'
type Modal = { type: 'action'; action: Action } | { type: 'discard'; next?: Source }
  | { type: 'capture'; cmd: Command; position: number } | { type: 'compare' } | { type: 'templates' }
type Choice = Source & { title: string; description?: string }
type Difference = { id: string; name: string; left?: string[]; right?: string[]; note?: string }
const wording: Record<Action, string> = {
  rename: '重命名方案', move: '移动到其他账号', copy: '复制方案', delete: '删除方案',
  default: '设为游戏默认', import: '导入方案', export: '导出副本', save: '保存修改', saveAs: '另存为新方案',
}
const success: Record<Action, string> = {
  rename: '已重命名', move: '方案已移动', copy: '方案已复制', delete: '方案已删除',
  default: '已更新账号配置，请登录游戏核对默认方案', import: '已导入方案', export: '已导出副本', save: '修改已保存', saveAs: '已创建方案',
}
const alphabet = [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ']
const empty: Changes = {}
const isSame = (left: string[], right: string[]) => left.length === right.length && left.every((key, index) => key === right[index])
const matchesName = (first: string, second: string) => Boolean(first && second && first.toLowerCase() === second.toLowerCase())
const errorText = (error: unknown) => error instanceof Error ? error.message : String(error)
const shortcutName = (source: Source, presets: Preset[]) => source.name || presets.find(item => item.id === source.preset)?.name || '标准排列'
const sourceKey = (source: Source) => JSON.stringify([source.name, source.preset])
const normalized = (chord: string) => chord.toLowerCase().replace(/ctrl/g, 'control').split('+').sort().join('+')
const displayKeys: Record<string, string> = {
  Control: 'Ctrl', Escape: 'Esc', Space: '空格', Backspace: '退格', LeftMouseButton: '左键',
  RightMouseButton: '右键', MiddleMouseButton: '中键', BackMouseButton: '侧键 1', ForwardMouseButton: '侧键 2',
  BracketOpen: '[', BracketClose: ']', SemiColon: ';', Minus: '−', Equals: '=', Apostrophe: "'", Comma: ',',
  Period: '.', Slash: '/', BackSlash: '\\', Grave: '\u0060', Left: '←', Right: '→', Up: '↑', Down: '↓',
}
const keyboardCode: Record<string, string> = {
  ArrowLeft: 'Left', ArrowRight: 'Right', ArrowUp: 'Up', ArrowDown: 'Down', Semicolon: 'SemiColon',
  Minus: 'Minus', Equal: 'Equals', BracketLeft: 'BracketOpen', BracketRight: 'BracketClose',
  Backslash: 'BackSlash', Quote: 'Apostrophe', Backquote: 'Grave', NumpadMultiply: 'NumPadMultiply',
  NumpadAdd: 'NumPadPlus', NumpadSubtract: 'NumPadMinus', NumpadDivide: 'NumPadDivide', NumpadDecimal: 'NumPadDecimal',
  NumpadEnter: 'Enter',
}
const keyName = (key: string) => key.split('+').map(part => displayKeys[part] || part.replace('NumPad', '小键盘 ')).join(' + ')
const commandMeta = (row: Command) => row.id.includes('/') ? row.id.split('/').at(-1)! : row.group
const readPhysicalKey = (code: string) => {
  if (/^Key[A-Z]$/.test(code)) return code.slice(3)
  if (/^Digit\d$/.test(code)) return code.slice(5)
  if (/^Numpad\d$/.test(code)) return 'NumPad' + code.slice(6)
  if (/^(?:F(?:[1-9]|1\d|2[0-4])|Enter|Tab|Space|Backspace|Escape|Home|End|PageUp|PageDown|Insert|Delete|Pause|PrintScreen|ScrollLock|CapsLock|NumLock|Slash|Comma|Period)$/.test(code)) return code
  return keyboardCode[code] || ''
}
function mergeKeys(commands: Command[], changes: Changes) {
  if (!Object.keys(changes).length) return commands
  const cells = new Map(commands.filter(row => row.group === '网格按键').map(row => [row.id, row]))
  return commands.map(row => {
    const own = Object.hasOwn(changes, row.id)
    const slot = row.slot && Object.hasOwn(changes, row.slot) ? cells.get(row.slot) : undefined
    if (!own && !slot) return row
    const original = slot ? changes[slot.id] ?? slot.base : []
    const base = slot ? [...new Set([...original, ...(row.id === 'Cancel' ? row.base.filter(key => key === 'F12' || key === 'Escape') : [])])] : row.base
    const custom = own ? changes[row.id] !== null : row.custom
    return { ...row, base, custom, keys: custom ? (own ? changes[row.id]! : row.keys) : base }
  })
}
function conflicts(rows: Command[]) {
  const grouped = new Map<string, Command[]>()
  const matches = new Map<string, Set<string>>()
  for (const row of rows) {
    const unit = row.id.split('/')[1]
    const scope = row.section === 'Commands' ? unit || (row.group === '通用指令' ? '通用' : '') : row.group
    if (!scope || row.id === 'TargetChoose' || row.id === 'TargetCancel' || row.group === '地图与扩展') continue
    for (const key of row.keys) {
      const label = [row.section, scope, normalized(key)].join(':')
      const seen = grouped.get(label) ?? []
      for (const previous of seen) {
        if (!previous.custom && !row.custom) continue
        for (const [source, other] of [[previous, row], [row, previous]]) {
          const related = matches.get(source.id) ?? new Set<string>()
          related.add(keyName(key) + ' · ' + other.name)
          matches.set(source.id, related)
        }
      }
      seen.push(row)
      grouped.set(label, seen)
    }
  }
  return matches
}
function difference(left: Command[], right: Command[], changes?: Changes): Difference[] {
  const before = new Map(left.map(row => [row.id, row]))
  const after = new Map(right.map(row => [row.id, row]))
  const rows: Difference[] = []
  for (const id of new Set([...before.keys(), ...after.keys()])) {
    const from = before.get(id)
    const to = after.get(id)
    const touched = changes && Object.hasOwn(changes, id)
    if (!touched && from && to && isSame(from.keys, to.keys)) continue
    const note = !changes ? undefined : !touched ? '网格联动' : changes[id] === null ? '恢复继承' : !changes[id]?.length ? '解绑' : '自定义'
    rows.push({ id, name: from?.name || to?.name || id, left: from?.keys, right: to?.keys, note })
  }
  return rows
}
function Cap({ value }: { value: string }) {
  return <kbd className="keys-cap" title={value}>{value.endsWith('MouseButton') && <Mouse size={13} />}{keyName(value)}</kbd>
}
function KeySet({ keys, max = Infinity }: { keys?: string[]; max?: number }) {
  if (!keys?.length) return <span className="keys-faint">{keys ? '未绑定' : '无此命令'}</span>
  return <span className="keys-set">{keys.slice(0, max).map((key, index) => <Cap key={index} value={key} />)}
    {keys.length > max && <span className="keys-overflow" title={keys.slice(max).map(keyName).join('、')}>+{keys.length - max}</span>}
  </span>
}
function Sheet({ title, subtitle, children, close, locked, wide }: {
  title: string; subtitle: string; children: ReactNode; close: () => void; locked?: boolean; wide?: boolean
}) {
  return <Dialog.Root open onOpenChange={opened => { if (!opened && !locked) close() }}>
    <Dialog.Portal><Dialog.Overlay className="keys-overlay" />
      <Dialog.Content className={'keys-dialog' + (wide ? ' keys-wide' : '')} onPointerDownOutside={event => event.preventDefault()}>
        <div className="keys-dialog-top"><Dialog.Title>{title}</Dialog.Title>
          <Dialog.Close className="keys-icon" aria-label="关闭" disabled={locked}><X size={18} /></Dialog.Close>
        </div>
        <Dialog.Description>{subtitle}</Dialog.Description>
        {children}
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>
}
function Picker({ children, label, items, current, select, wide = false }: {
  children: ReactNode; label: string; items: { id: string; title: string; note?: string; group?: string; active?: boolean }[];
  current: string; select: (id: string) => void; wide?: boolean
}) {
  return <Menu.Root><Menu.Trigger className={'keys-picker' + (wide ? ' keys-full' : '')} aria-label={label}>
    {children}<ChevronDown size={15} />
  </Menu.Trigger><Menu.Portal>
    <Menu.Content className="keys-menu" sideOffset={6} align="start" collisionPadding={14}>
      {items.map((item, index) => <div key={item.id}>
        {item.group && item.group !== items[index - 1]?.group && <Menu.Label>{item.group}</Menu.Label>}
        <Menu.Item className="keys-item" onSelect={() => select(item.id)} textValue={item.title}>
          <span className="keys-label"><b>{item.title}</b>{item.note && <small>{item.note}</small>}</span>
          {item.active && <Star size={14} className="keys-accent" fill="currentColor" aria-label="游戏默认" />}
          {item.id === current && <Check size={15} className="keys-accent" />}
        </Menu.Item>
      </div>)}
    </Menu.Content>
  </Menu.Portal></Menu.Root>
}
function BindDialog({ cmd, position, commit, close }: {
  cmd: Command; position: number; commit: (value: string[]) => void; close: () => void
}) {
  const [key, setKey] = useState('')
  const [modifiers, setModifiers] = useState<string[]>([])
  const pinned = useRef<string[]>([])
  const [hint, setHint] = useState('')
  const candidate = [...modifiers, key].filter(Boolean).join('+')
  const entered = key || modifiers.length === 1
  const duplicate = candidate && cmd.keys.some((value, index) => position !== index && normalized(candidate) === normalized(value))
  const replacement = cmd.keys[position]
  const choices = ['LeftMouseButton', 'RightMouseButton', 'MiddleMouseButton', 'BackMouseButton', 'ForwardMouseButton', 'Tab', 'Escape', 'Enter']
  useEffect(() => {
    const listener = (event: KeyboardEvent) => {
      if (event.code === 'Escape' || event.code === 'Tab') return
      if (event.code === 'Enter' && event.target instanceof HTMLButtonElement) return
      event.preventDefault()
      event.stopPropagation()
      if (event.repeat) return
      const held = [event.ctrlKey && 'Control', event.altKey && 'Alt', event.shiftKey && 'Shift'].filter(Boolean) as string[]
      const mods = [...new Set([...pinned.current, ...held])]
      const trigger = readPhysicalKey(event.code)
      if (event.metaKey || (!trigger && !/^(Alt|Control|Shift)/.test(event.code))) {
        setHint('此按键暂不支持，请换一个按键。')
        setKey('')
        setModifiers([])
        return
      }
      setHint('')
      setKey(trigger)
      setModifiers(mods)
    }
    window.addEventListener('keydown', listener, true)
    return () => window.removeEventListener('keydown', listener, true)
  }, [])
  const change = (mode: 'bind' | 'remove' | 'primary') => {
    const next = [...cmd.keys]
    if (mode === 'bind') next.splice(position, 1, candidate)
    if (mode === 'remove') next.splice(position, 1)
    if (mode === 'primary') next.unshift(...next.splice(position, 1))
    commit(next)
    close()
  }
  return <Sheet title={(replacement ? '修改' : '添加') + (position === 0 ? '主键' : '副键 ' + position)} subtitle={cmd.name} close={close}>
    <div className="keys-dialog-body">
      <div className="keys-listen" tabIndex={0} aria-live="polite" onContextMenu={event => event.preventDefault()} onPointerDown={event => {
        const mouse = ['LeftMouseButton', 'MiddleMouseButton', 'RightMouseButton', 'BackMouseButton', 'ForwardMouseButton'][event.button]
        if (!mouse) return
        event.preventDefault()
        const held = [event.ctrlKey && 'Control', event.altKey && 'Alt', event.shiftKey && 'Shift'].filter(Boolean) as string[]
        setHint(''); setKey(mouse); setModifiers([...new Set([...pinned.current, ...held])])
      }}>
        {candidate ? <Cap value={candidate} /> : <><Keyboard size={28} /><strong>按下按键或组合键</strong></>}
        <small>{duplicate ? '这个功能已经绑定了此键。' : hint || (replacement ? '原按键：' + keyName(replacement) : '也可以在下方选择鼠标键或特殊按键')}</small>
      </div>
      <div className="keys-picks">{['Control', 'Alt', 'Shift'].map(mod => <button key={mod} aria-pressed={modifiers.includes(mod)} onClick={() => {
        pinned.current = modifiers.includes(mod) ? modifiers.filter(value => value !== mod) : [...modifiers, mod]
        setHint(''); setModifiers(pinned.current)
      }}>{keyName(mod)}</button>)}<span className="keys-faint">组合键，可多选</span></div>
      <div className="keys-picks">{choices.map(value => <button key={value} aria-pressed={key === value} onClick={() => { setHint(''); setKey(value) }}>
        {value.endsWith('MouseButton') && <Mouse size={13} />}{keyName(value)}
      </button>)}</div>
      {position === 0 && cmd.keys.length > 1 && <p className="keys-faint">移除主键后，第一个副键会成为主键。</p>}
    </div>
    <div className="keys-footer">{replacement && <button className="keys-link keys-danger" onClick={() => change('remove')}>移除按键</button>}
      {replacement && position > 0 && <button className="keys-link" onClick={() => change('primary')}>移到主键</button>}
      <span className="keys-spacer" /><button className="keys-btn" onClick={close}>取消</button>
      <button className="keys-btn keys-primary" disabled={!entered || Boolean(duplicate) || candidate === replacement} onClick={() => change('bind')}>应用</button>
    </div>
  </Sheet>
}
function Diffs({ rows, left, right }: { rows: Difference[]; left: string; right: string }) {
  const [count, setCount] = useState(50)
  return <div className="keys-diffs">
    <div className="keys-diff keys-diff-head"><span>{rows.length} 项差异</span><span title={left}>{left}</span><ArrowRight size={13} /><span title={right}>{right}</span></div>
    {rows.slice(0, count).map(row => <div className="keys-diff" key={row.id}>
      <span title={row.id}>{row.name}{row.note && <small>{row.note}</small>}</span>
      <KeySet keys={row.left} /><ArrowRight size={13} /><KeySet keys={row.right} />
    </div>)}
    {rows.length > count && <button className="keys-link" onClick={() => setCount(count + 100)}>再显示 {Math.min(100, rows.length - count)} 项</button>}
    {!rows.length && <div className="keys-empty"><CheckCircle2 size={24} />所有可见功能的按键都相同。</div>}
  </div>
}
function Compare({ selected, options, rows, invoke, account, close }: {
  selected: Choice; options: Choice[]; rows: Command[]; invoke: Props['invoke']; account: string; close: () => void
}) {
  const [choice, setChoice] = useState(options.find(item => sourceKey(item) !== sourceKey(selected)) ?? options[0])
  const [result, setResult] = useState<Difference[]>()
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    setResult(undefined); setError('')
    invoke<Model>('keysView', { account, name: choice.name, preset: choice.preset }).then(model => {
      if (active) setResult(difference(rows, model.commands))
    }).catch(reason => { if (active) setError(errorText(reason)) })
    return () => { active = false }
  }, [account, choice, rows])
  return <Sheet title="比较快捷键" subtitle="左侧为当前方案（包含未保存的修改），右侧为选择的对照方案。" close={close} wide>
    <Picker label="对照方案" items={options.map(item => ({ id: sourceKey(item), title: item.title, group: item.name ? '我的方案' : '内置模板' }))}
      current={sourceKey(choice)} select={id => setChoice(options.find(item => sourceKey(item) === id)!)} wide>
      <ArrowRightLeft size={16} /><b>{choice.title}</b>
    </Picker>
    <div className="keys-dialog-body">{error ? <p className="keys-danger">{error}</p> : result ? <Diffs key={sourceKey(choice)} rows={result} left={selected.title} right={choice.title} /> : <Loading />}</div>
    <div className="keys-footer"><span className="keys-spacer" /><button className="keys-btn" onClick={close}>关闭</button></div>
  </Sheet>
}
function Loading() { return <div className="keys-empty"><LoaderCircle size={23} className="keys-spin" />正在读取键位…</div> }

function ApplySheet({ action, source, owner, accounts, model, changes, title, invoke, onDone, close, notice }: {
  action: Action; source: Source; owner: Owner; accounts: Owner[]; model?: Model; changes: Changes; title: string;
  invoke: Props['invoke']; onDone: (name: string, targetAccount: string) => Promise<void>; close: () => void; notice: Props['notice']
}) {
  const save = action === 'save' || action === 'saveAs'
  const otherAccount = action === 'copy' || action === 'move'
  const destinations = action === 'move' ? accounts.filter(item => item.id !== owner.id) : accounts
  const [targetAccount, setTargetAccount] = useState((otherAccount ? destinations.find(item => item.id !== owner.id) : undefined)?.id ?? owner.id)
  const targetOwner = accounts.find(item => item.id === targetAccount)
  const [name, setName] = useState(action === 'saveAs' ? title + ' 副本' : action === 'copy' && targetAccount === owner.id ? title + ' 副本' : source.name)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [preview, setPreview] = useState<Difference[]>()
  const [warnings, setWarnings] = useState<string[]>([])
  const named = otherAccount || action === 'rename' || action === 'saveAs'
  const target = name.trim()
  const issue = !targetOwner ? '未找到目标账号。' : !named ? '' : !target ? '请填写新方案名称。' :
    /[\\/:*?"<>|;#=']|\.$|\.sc2hotkeys$/i.test(target) ? '请输入不含路径、扩展名或特殊符号的方案名。' :
    targetOwner.schemes.some(item => matchesName(item.name, target)) ? '此账号已有同名方案，请换个名称。' : ''
  useEffect(() => {
    if (!save || !model) return
    let active = true
    invoke<Model>('keysView', { account: owner.id, name: source.name, preset: source.preset, changes }).then(next => {
      if (!active) return
      if (source.name && next.hash !== model.hash) throw new Error('原文件已有变化，请先重新打开方案。')
      const possible = conflicts(next.commands)
      setWarnings(next.commands.filter(row => Object.hasOwn(changes, row.id) && possible.has(row.id)).map(row => row.name))
      setPreview(difference(model.commands, next.commands, changes))
    }).catch(reason => { if (active) setError(errorText(reason)) })
    return () => { active = false }
  }, [save, owner.id, source.name, source.preset, changes, model])
  async function apply() {
    if (busy || issue || (save && !preview)) return
    setBusy(true); setError('')
    try {
      const args = { account: owner.id, name: source.name, hash: model?.hash ?? '', target, confirmed: true }
      const result = save ? await invoke<{name: string}>('keysSave', { ...args, preset: source.preset, changes }) :
        await invoke<{name: string}>('keysAction', { ...args, operation: action, targetAccount })
      notice(success[action])
      await onDone(result?.name || target, targetAccount)
    } catch (reason) {
      setError(errorText(reason)); setBusy(false)
    }
  }
  const message: Record<Action, string> = {
    save: '仅写入下方改动，保存前请退出游戏和编辑器。',
    saveAs: '在当前账号下新建一个方案，原方案保持不变。',
    rename: '只更改当前账号里的方案名称。', copy: '源账号会保留这份方案，目标账号将新增一份副本。',
    move: '确认目标副本后，将从原账号移除这份方案。', delete: '从当前账号移除此方案。请核对名称和账号。',
    default: '修改此账号的游戏默认方案，可能影响同一账号的不同地区。请退出游戏后确认，再登录核对。',
    import: '选择本机 .SC2Hotkeys 文件，按原文件名添加到此账号，同名时停止。',
    export: '选择一个保存位置，导出当前方案的文件副本。',
  }
  return <Sheet title={wording[action]} subtitle={message[action]} close={close} locked={busy} wide={save}>
    <div className="keys-dialog-body">
      <div className="keys-receipt"><Keyboard size={17} /><span className="keys-label"><b>{action === 'import' ? owner.label : title}</b>
        <small>{action === 'import' ? '导入到此账号' : owner.label}</small></span>
        {action === 'default' && <span className="keys-faint">原方案：{owner.current || '未指定'}</span>}
      </div>
      {otherAccount && <div className="keys-field"><span>目标账号</span>
        <Picker label="目标账号" current={targetAccount} select={id => { setTargetAccount(id); setError('') }}
          items={destinations.map(item => ({ id: item.id, title: item.label, note: item.id === owner.id ? '当前账号' : undefined }))} wide>
          <b>{targetOwner?.label || '请选择账号'}</b>
        </Picker>
      </div>}
      {named && <label className="keys-field"><span>方案名称</span><input autoFocus maxLength={100} value={name} placeholder="输入新方案名" onFocus={event => event.currentTarget.select()}
        onChange={event => { setName(event.target.value); if (!save || preview) setError('') }} disabled={busy} /></label>}
      {issue && <p className="keys-danger" role="alert">{issue}</p>}
      {warnings.length > 0 && <p className="keys-warning"><TriangleAlert size={15} />按键可能与其他功能重叠：{warnings.join('、')}</p>}
      {save && (preview?.length ? <Diffs rows={preview} left="原按键" right="新按键" /> : !preview && !error ? <Loading /> : null)}
      {error && <p className="keys-danger" role="alert">{error}</p>}
    </div>
    <div className="keys-footer"><span className="keys-spacer" /><button className="keys-btn" disabled={busy} onClick={close}>取消</button>
      <button className={'keys-btn ' + (action === 'delete' ? 'keys-remove' : 'keys-primary')} disabled={Boolean(issue) || busy || (save && !preview)} onClick={apply}>
        {busy && <LoaderCircle size={16} className="keys-spin" />}{action === 'import' || action === 'export' ? '选择文件…' : action === 'save' ? '确认保存' : action === 'saveAs' ? '创建方案' : '确认' + wording[action]}
      </button></div>
  </Sheet>
}
function CommandList({ rows, focus, select, capture, changes, collision, reset }: {
  rows: Command[]; focus?: Command; select: (id: string) => void; capture: (cmd: Command, position: number) => void;
  changes: Changes; collision: Map<string, Set<string>>; reset: () => void
}) {
  const root = useRef<HTMLDivElement>(null)
  const virtual = useVirtualizer({ count: rows.length, getScrollElement: () => root.current, estimateSize: () => 57, overscan: 7 })
  const index = rows.findIndex(row => row.id === focus?.id)
  useEffect(() => {
    if (index >= 0) virtual.scrollToIndex(index, { align: 'auto' })
  }, [index, focus?.id])
  return <div className="keys-results">
    <div className="keys-row keys-label-row"><span>功能 <small>{rows.length.toLocaleString()}</small></span><span>主键</span><span>副键</span></div>
    <div ref={root} className="keys-scroll" tabIndex={0} role="listbox" aria-label="可编辑的功能" aria-activedescendant={index >= 0 ? 'keys-command-' + index : undefined}
      onKeyDown={event => {
        const next: Record<string, number> = { ArrowDown: index + 1, ArrowUp: index - 1, Home: 0, End: rows.length - 1, PageDown: index + 7, PageUp: index - 7 }
        if (Object.hasOwn(next, event.key) && rows.length) {
          event.preventDefault(); select(rows[Math.max(0, Math.min(rows.length - 1, next[event.key]))].id)
        } else if (event.key === 'Enter' && focus) { event.preventDefault(); capture(focus, 0) }
      }}>
      {rows.length ? <div className="keys-virtual" style={{ height: virtual.getTotalSize() }}>
        {virtual.getVirtualItems().map(item => {
          const row = rows[item.index]
          return <button key={row.id} tabIndex={-1} id={'keys-command-' + item.index} role="option" aria-selected={row.id === focus?.id}
            className="keys-row keys-option" style={{ transform: 'translateY(' + item.start + 'px)' }} title={row.name + ' · ' + row.id}
            onClick={() => { select(row.id); root.current?.focus({ preventScroll: true }) }} onDoubleClick={() => capture(row, 0)}>
            <span className="keys-label"><b>{row.name}</b>
              <small>{Object.hasOwn(changes, row.id) ? <em>已修改</em> : row.custom ? <em>自定义</em> : null}{commandMeta(row)}
                {collision.has(row.id) && <TriangleAlert size={12} className="keys-amber" />}</small>
            </span>
            <KeySet keys={row.keys.slice(0, 1)} />
            {row.keys.length > 1 ? <KeySet keys={row.keys.slice(1)} max={1} /> : <span className="keys-faint">—</span>}
          </button>
        })}
      </div> : <div className="keys-empty"><Search size={24} />没有匹配的功能<button className="keys-link" onClick={reset}>清除筛选</button></div>}
    </div>
  </div>
}
function Inspector({ row, collision, change, capture, goTo, modified }: {
  row: Command; collision?: Set<string>; change: (row: Command, value: string[] | null) => void;
  capture: (cmd: Command, position: number) => void; goTo: (id: string) => void; modified: boolean
}) {
  const rapid = row.id === 'TargetChoose'
  const secondary = row.keys.slice(1)
  const missing = alphabet.filter(letter => !secondary.some(key => key.toUpperCase() === letter))
  function completeAlphabet() {
    const primary = row.keys[0]
    const preserve = primary && !/^[a-z]$/i.test(primary)
    const existing = preserve ? row.keys : ['LeftMouseButton', ...row.keys.filter(key => key.toLowerCase() !== 'leftmousebutton')]
    const available = new Set(existing.map(key => key.toUpperCase()))
    change(row, [...existing, ...alphabet.filter(letter => !available.has(letter))])
  }
  return <div className="keys-inspect" key={row.id}>
    <div className="keys-inspector-head"><span className="keys-mark">{rapid ? <Crosshair size={23} /> : <KeyRound size={21} />}</span>
      <span className="keys-label"><strong>{row.name}</strong><small>{row.group} · {modified ? '待保存' : row.custom ? '自定义' : '继承模板'}</small></span>
    </div>
    <div className="keys-controls">
      <div className="keys-binding-title"><strong>主键</strong><span className="keys-faint">点击键帽重新录入</span></div>
      <button className="keys-big-cap" onClick={() => capture(row, 0)} aria-label={'编辑主键 ' + (row.keys[0] || '未绑定')}>
        {row.keys.length ? <Cap value={row.keys[0]} /> : <><Plus size={16} />添加主键</>}<Pencil size={14} />
      </button>
      <div className="keys-binding-title"><strong>副键 <small>{secondary.length}</small></strong>
        <button className="keys-link" onClick={() => capture(row, row.keys.length)} disabled={!row.keys.length}><Plus size={14} />添加副键</button></div>
      <div className="keys-edit-set">{secondary.length ? secondary.map((key, index) => <button aria-label={'编辑副键 ' + (index + 1) + ' ' + keyName(key)}
        key={index} onClick={() => capture(row, index + 1)}><Cap value={key} /></button>) : <span className="keys-faint">{row.keys.length ? '暂无副键' : '先设置主键，然后添加副键。'}</span>}</div>
      {rapid && <div className="keys-rapid"><div><Zap size={16} /><strong>快速施法</strong>
        <button className="keys-link" disabled={!missing.length} onClick={completeAlphabet}>
          {missing.length ? <><Sparkles size={14} />补全 A–Z</> : <><Check size={14} />A–Z 已齐全</>}
        </button></div><p>让技能键也能确认施法目标。{/^[a-z]$/i.test(row.keys[0] || '') ? '补全时将鼠标左键设为主键，原字母主键移到副键。' : '补全时保留已有按键和顺序。'}</p></div>}
      {collision && <div className="keys-caution"><strong><TriangleAlert size={14} />以下按键可能重叠</strong>
        {[...collision].slice(0, 6).map(name => <span key={name}>{name}</span>)}<small>不同命令面板可复用按键。</small></div>}
      {row.slot && <button className="keys-link" onClick={() => goTo(row.slot!)}><Grid3X3 size={15} />查看对应网格按键</button>}
      <div className="keys-inherit"><span>{row.slot ? '网格键位' : '模板键位'}</span>{row.known === false ? <span>未收录</span> : <KeySet keys={row.base} />}</div>
      <small className="keys-code" title={row.id}>{row.id}</small>
    </div>
    <div className="keys-inspector-bottom">
      <button className="keys-link" disabled={!row.custom} onClick={() => change(row, null)}><RotateCcw size={14} />{row.known === false ? '移除覆盖' : '恢复默认'}</button>
      <button className="keys-link keys-muted" disabled={!row.keys.length} onClick={() => change(row, [])}><Unlink2 size={14} />清空绑定</button>
    </div>
  </div>
}
export default function Keys({ data, account, invoke, refresh, notice, dirty }: Props) {
  return <Workspace key={account} {...{ data, account, invoke, refresh, notice, dirty }} />
}
function Workspace({ data, account, invoke, refresh, notice, dirty }: Props) {
  const owner = data.accounts.find(item => item.id === account)
  const presets = data.presets
  const options: Choice[] = [
    ...(owner?.schemes ?? []).map(item => ({ name: item.name, preset: '', title: item.name })),
    ...presets.map(item => ({ name: '', preset: item.id, title: item.name, description: item.description })),
  ]
  const initial = options.find(item => matchesName(item.name, owner?.current ?? '')) ?? options[0] ?? { name: '', preset: 'standard' }
  const [source, setSource] = useState<Source>(initial)
  const [model, setModel] = useState<Model>()
  const [loadError, setLoadError] = useState('')
  const [version, setVersion] = useState(0)
  const [history, setHistory] = useState<Changes[]>([empty])
  const [cursor, setCursor] = useState(0)
  const [modal, setModal] = useState<Modal>()
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('全部分类')
  const [filter, setFilter] = useState('全部')
  const [focus, setFocus] = useState('TargetChoose')
  const searchRef = useRef<HTMLInputElement>(null)
  const changes = history[cursor] ?? empty
  const touched = Object.keys(changes).length
  const rows = useMemo(() => mergeKeys(model?.commands ?? [], changes), [model, changes])
  const collisions = useMemo(() => conflicts(rows), [rows])
  const kinds = useMemo(() => [...new Set(rows.map(row => row.group))], [rows])
  const visible = useMemo(() => {
    const terms = search.trim().toLowerCase().split(/\s+/).filter(Boolean)
    return rows.filter(row => {
      if (category !== '全部分类' && category !== row.group) return false
      if (filter === '自定义' && !row.custom || filter === '待保存' && !Object.hasOwn(changes, row.id) || filter === '可能冲突' && !collisions.has(row.id)) return false
      if (!terms.length) return true
      const words = [row.name, row.id, row.group, row.id === 'TargetChoose' ? '自动释放技能 速施法 rapid fire' : '', ...row.keys, ...row.keys.map(keyName)].join(' ').toLowerCase()
      return terms.every(term => words.includes(term))
    })
  }, [rows, search, category, filter, collisions, changes])
  const active = visible.find(row => row.id === focus) ?? visible[0]
  const isDefault = matchesName(owner?.current ?? '', source.name)
  const preset = presets.find(item => item.id === (model?.preset || source.preset))
  const title = shortcutName(source, presets)
  const editing = Boolean(source.name)
  const saveAction = editing ? 'save' : 'saveAs'
  const close = () => setModal(undefined)
  const action = (value: Action) => setModal({ type: 'action', action: value })
  const capture = (cmd: Command, position: number) => setModal({ type: 'capture', cmd, position })
  const reset = () => { setCategory('全部分类'); setFilter('全部'); setSearch('') }
  const goTo = (id: string) => { reset(); setFocus(id) }
  const clear = () => { setCursor(0); setHistory([empty]); dirty(false) }
  const load = (next: Source) => {
    setModel(undefined); setLoadError(''); setSource({ name: next.name, preset: next.preset }); setVersion(value => value + 1)
    clear(); reset(); setFocus('TargetChoose'); close()
  }
  const choose = (next: Source) => {
    if (sourceKey(next) === sourceKey(source)) { close(); return }
    if (touched) setModal({ type: 'discard', next }); else load(next)
  }
  useEffect(() => {
    let current = true
    invoke<Model>('keysView', { name: source.name, preset: source.preset, account }).then(result => {
      if (current) setModel(result)
    }).catch(reason => { if (current) setLoadError(errorText(reason)) })
    return () => { current = false }
  }, [account, source.name, source.preset, version])
  const dirtyState = useRef<boolean | undefined>(undefined)
  useEffect(() => {
    if (dirtyState.current === Boolean(touched)) return
    dirtyState.current = Boolean(touched)
    dirty(Boolean(touched))
  }, [touched, dirty])
  function change(row: Command, value: string[] | null) {
    const before = model?.commands.find(item => item.id === row.id)
    if (!before) return
    const next = { ...changes, [row.id]: value }
    if ((value === null && !before.custom) || (value !== null && before.custom && isSame(before.keys, value))) delete next[row.id]
    const stack = [...history.slice(0, cursor + 1), next].slice(-81)
    setHistory(stack); setCursor(stack.length - 1)
    if (value === null && filter === '自定义') setFilter('全部')
  }
  useEffect(() => {
    if (modal) return
    const shortcut = (event: KeyboardEvent) => {
      if (!event.ctrlKey || event.altKey || event.metaKey || event.repeat) return
      if (event.code === 'KeyF') { event.preventDefault(); searchRef.current?.select(); return }
      if (event.target instanceof HTMLInputElement) return
      if (event.code === 'KeyS' && model && owner && (touched || !editing || event.shiftKey)) {
        event.preventDefault(); action(event.shiftKey ? 'saveAs' : saveAction)
      } else if (event.code === 'KeyZ' && !event.shiftKey) {
        event.preventDefault(); setCursor(position => Math.max(0, position - 1))
      } else if (event.code === 'KeyY' || (event.code === 'KeyZ' && event.shiftKey)) {
        event.preventDefault(); setCursor(position => Math.min(history.length - 1, position + 1))
      }
    }
    window.addEventListener('keydown', shortcut)
    return () => window.removeEventListener('keydown', shortcut)
  }, [modal, model, owner, history, touched, editing])
  async function completed(name: string, targetAccount: string) {
    if (modal?.type !== 'action') return
    const operation = modal.action
    close()
    if (operation === 'save' || operation === 'saveAs') clear()
    if (operation === 'delete' || operation === 'move') load(options.find(item => item.name !== source.name) ?? { name: '', preset: 'standard' })
    else if (['rename', 'import', 'save', 'saveAs'].includes(operation) || (operation === 'copy' && targetAccount === account)) load({ name, preset: '' })
    try { await refresh() } catch (reason) { notice('操作已完成，刷新失败：' + errorText(reason)) }
  }
  const filters = ['全部','自定义','待保存','可能冲突']
  const selectors = options.map(item => ({id: sourceKey(item), title: item.title, note: item.description, group: item.name ? '我的方案' : '内置模板', active: matchesName(item.name, owner?.current ?? '')}))
  return <div className="keys">
    <div className="keys-heading"><h1>快捷键</h1>
      {owner && <span className="keys-current" title={owner.label + ' · 账号配置中的默认方案'}><Star size={13} />游戏默认：{owner.current || '未指定'}</span>}
      <span className="keys-spacer" />
      {owner && <button className="keys-link keys-muted" disabled={Boolean(touched)} title={touched ? '请先保存或放弃当前修改' : '导入本机文件'} onClick={() => action('import')}><FileInput size={16} />导入</button>}
      <button className="keys-btn" onClick={() => setModal({ type: 'templates' })}><Plus size={16} />从模板新建</button>
    </div>
    <div className="keys-toolbar">
      <Picker label="切换快捷键方案" current={sourceKey(source)} items={selectors} select={id => choose(options.find(item => sourceKey(item) === id)!)}>
        <span className="keys-mark"><Keyboard size={21} /></span>
        <span className="keys-label"><b title={title}>{title}</b><small>{editing ? '基于 ' + (preset?.name ?? '游戏模板') : '内置模板 · 另存为后使用'}</small></span>
      </Picker>
      {isDefault && <span className="keys-default"><CheckCircle2 size={13} />游戏默认</span>}
      {editing && !isDefault && <button className="keys-link" disabled={!model || Boolean(touched)} title={touched ? '请先保存修改' : '将此方案设为账号默认'} onClick={() => action('default')}><Star size={14} />设为默认</button>}
      <span className="keys-spacer" />
      <button className="keys-icon" disabled={!model || options.length < 2} title="比较方案" aria-label="比较方案" onClick={() => setModal({ type: 'compare' })}><ArrowLeftRight size={17} /></button>
      <Menu.Root><Menu.Trigger className="keys-icon" aria-label="管理方案" title="管理方案"><Ellipsis size={19} /></Menu.Trigger><Menu.Portal>
        <Menu.Content className="keys-menu" align="end" sideOffset={6}>
          <Menu.Item className="keys-item" disabled={!owner || !model} onSelect={() => action('saveAs')}><Save size={15} />另存为新方案</Menu.Item>
          <Menu.Item className="keys-item" disabled={!model || options.length < 2} onSelect={() => setModal({ type: 'compare' })}><ArrowRightLeft size={15} />比较方案</Menu.Item>
          {editing && <><Menu.Separator />
            {([['copy', Copy], ['move', FolderInput], ['rename', Pencil], ['export', FileDown], ['delete', Trash2]] as const).map(([operation, Icon]) =>
              <Menu.Item key={operation} className={'keys-item' + (operation === 'delete' ? ' keys-danger' : '')} disabled={!model || Boolean(touched) || (isDefault && ['delete','rename','move'].includes(operation)) || (operation === 'move' && data.accounts.length < 2)}
                onSelect={() => action(operation)}><Icon size={15} />{wording[operation]}</Menu.Item>)}
            {(touched || isDefault) ? <small className="keys-menu-note">{touched ? '管理文件前请先保存或放弃修改。' : '请先更换默认方案，再改名、移动或删除。'}</small> : null}
          </>}
        </Menu.Content>
      </Menu.Portal></Menu.Root>
      <span className="keys-rule" />
      <button className="keys-icon" disabled={!cursor} title="撤销 Ctrl+Z" aria-label="撤销" onClick={() => setCursor(cursor - 1)}><Undo2 size={16} /></button>
      <button className="keys-icon" disabled={cursor === history.length - 1} title="重做 Ctrl+Y" aria-label="重做" onClick={() => setCursor(cursor + 1)}><Redo2 size={16} /></button>
      <button className="keys-btn keys-primary" disabled={!owner || !model || (editing && !touched)} title={!owner ? '请先选择游戏账号' : '预览并保存 Ctrl+S'} onClick={() => action(saveAction)}>
        <Save size={15} />{editing ? '保存修改' : '另存为'}{touched > 0 && <span>{touched}</span>}
      </button>
    </div>
    {!owner && <div className="keys-note"><CircleHelp size={15} />可先浏览内置模板。选择游戏账号后即可另存为自己的方案。</div>}
    {loadError ? <div className="keys-empty"><CircleAlert size={24} />{loadError}<button className="keys-link" onClick={() => load(source)}>重新读取</button></div> : !model ? <Loading /> :
      <div className="keys-work">
        <div className="keys-catalog">
          <div className="keys-searchbar"><div className="keys-query"><Search size={16} /><input type="text" ref={searchRef} placeholder="搜索功能、单位或按键" aria-label="搜索功能、单位或按键" value={search} onChange={event => setSearch(event.target.value)} />
            {search && <button className="keys-icon" aria-label="清除搜索" onClick={() => setSearch('')}><X size={13} /></button>}</div>
            <Picker label="功能分类" current={category} select={setCategory} items={['全部分类', ...kinds].map(group => ({ id:group, title:group }))}><Layers3 size={14} />{category}</Picker>
          </div>
          <div className="keys-filters">{filters.map(item => <button key={item} aria-pressed={filter === item} onClick={() => setFilter(item)}>
            {item}{item === '可能冲突' && collisions.size > 0 && <span>{collisions.size}</span>}{item === '待保存' && touched > 0 && <span>{touched}</span>}
          </button>)}<span className="keys-spacer" />{Boolean(touched) && <button className="keys-reset" title="放弃全部未保存的修改" aria-label="放弃全部修改" onClick={() => setModal({ type: 'discard' })}><RotateCcw size={14} /></button>}</div>
          <CommandList rows={visible} focus={active} select={setFocus} capture={capture} changes={changes} collision={collisions} reset={reset} />
        </div>
        {active ? <Inspector key={active.id} row={active} collision={collisions.get(active.id)} capture={capture} change={change} goTo={goTo} modified={Object.hasOwn(changes, active.id)} /> :
          <div className="keys-inspect keys-empty"><Keyboard size={27} />选择一个功能，编辑主键和副键</div>}
      </div>}
    {modal?.type === 'capture' && <BindDialog cmd={modal.cmd} position={modal.position} close={close} commit={value => change(modal.cmd, value)} />}
    {modal?.type === 'action' && owner && <ApplySheet action={modal.action} {...{ owner, source, model, changes, invoke, title, close, notice }} accounts={data.accounts} onDone={completed} />}
    {modal?.type === 'compare' && <Compare selected={{ ...source, title }} {...{ rows, options, invoke, account, close }} />}
    {modal?.type === 'discard' && <Sheet title="放弃未保存的修改？" subtitle={'「' + title + '」有 ' + touched + ' 个功能尚未保存。放弃后无法恢复这份草稿。'} close={close}>
      <div className="keys-footer"><span className="keys-spacer" /><button className="keys-btn" onClick={close}>继续编辑</button>
        <button className="keys-btn keys-remove" onClick={() => { if (modal.next) load(modal.next); else { clear(); close() } }}>放弃修改</button></div>
    </Sheet>}
    {modal?.type === 'templates' && <Sheet title="从游戏模板新建" subtitle="先打开模板，调整主键和副键，再另存为自己的方案。" close={close}>
      <div className="keys-dialog-body keys-templates">{presets.map(template => <button key={template.id} onClick={() => choose({ name: '', preset: template.id })}>
        <span className="keys-mark">{template.id.startsWith('grid') ? <Grid3X3 size={19} /> : template.id === 'classic' ? <History size={19} /> : <Keyboard size={19} />}</span>
        <span className="keys-label"><b>{template.name}</b><small>{template.description}</small></span><ArrowRight size={15} />
      </button>)}</div>
    </Sheet>}
  </div>
}
