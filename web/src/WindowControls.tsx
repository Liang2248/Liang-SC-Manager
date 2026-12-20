import { useEffect, useLayoutEffect, useState } from 'react'
import { Copy, Minus, Square, X } from 'lucide-react'
import './window.css'

declare global {
  interface Window { __liangSetMaximized?: (value: boolean) => void }
}

type Props = {
  invoke: (action: string, args: Record<string, unknown>) => Promise<unknown>
  notice: (message: string) => void
}
const edges = ['n', 'ne', 'e', 'se', 's', 'sw', 'w', 'nw'] as const
const dragRegions = '.window-drag, .brand, .keys-heading, .lib-top, .settings > h1'

export default function WindowControls({ invoke, notice }: Props) {
  const [maximized, setMaximized] = useState(false)
  useLayoutEffect(() => {
    window.__liangSetMaximized = setMaximized
    return () => { delete window.__liangSetMaximized }
  }, [])
  function operate(operation: 'minimize' | 'toggleMaximize' | 'drag' | 'resize', edge?: typeof edges[number]) {
    void invoke('window', { operation, edge }).catch(error => notice(error instanceof Error ? error.message : String(error)))
  }
  useEffect(() => {
    function onMouseDown(event: MouseEvent) {
      const target = event.target
      if (event.button !== 0 || event.defaultPrevented || !(target instanceof Element)) return
      if (!target.closest(dragRegions) || target.closest('button,input,select,a,[role=button],[data-no-drag]')) return
      event.preventDefault()
      operate(event.detail === 2 ? 'toggleMaximize' : 'drag')
    }
    document.addEventListener('mousedown', onMouseDown)
    return () => document.removeEventListener('mousedown', onMouseDown)
  }, [invoke, notice])
  const sizeLabel = maximized ? '还原窗口' : '最大化窗口'
  return <>
    <div className="window-drag" aria-hidden="true" />
    <div className="window-controls" role="group" aria-label="窗口控制">
      <button aria-label="最小化窗口" title="最小化" onClick={() => operate('minimize')}><Minus size={16} /></button>
      <button aria-label={sizeLabel} title={maximized ? '还原' : '最大化'} onClick={() => operate('toggleMaximize')}>
        {maximized ? <Copy size={14} /> : <Square size={14} />}
      </button>
      <button className="window-close" aria-label="关闭窗口" title="关闭 (Alt+F4)" onClick={() => window.__liangClose?.()}><X size={17} /></button>
    </div>
    {!maximized && edges.map(edge => <span key={edge} aria-hidden="true" className="window-resize" data-edge={edge}
      onPointerDown={event => {
        if (!event.isPrimary || event.button !== 0) return
        event.preventDefault()
        operate('resize', edge)
      }} />)}
  </>
}
