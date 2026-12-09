import { useState } from 'react'
import { useNavigate } from 'react-router'
import { ArrowDown, ArrowUp, Eye, Search } from 'lucide-react'
import { ConfirmButton } from '@/components/ConfirmButton'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  moveTab,
  removeDoc,
  renameTab,
  toNote,
  toTab,
  type ApplyCatalog,
} from '@/components/portfolio/catalogDocs'
import { cn } from '@/lib/utils'
import type { CatalogProject } from '@/lib/types'

/** 문서를 화면 탭으로 보일지, 검색에만 쓸지와 탭 이름·순서를 바꾼다. 바꾸면 바로 저장·재수집한다. */
export function DocSettings({
  project,
  file,
  kind,
  index,
  busy,
  apply,
}: {
  project: CatalogProject
  file: string
  kind: 'tab' | 'note'
  index: number
  busy: boolean
  apply: ApplyCatalog
}) {
  const navigate = useNavigate()
  const tab = kind === 'tab' ? project.tabs[index] : null
  const [label, setLabel] = useState(tab?.label ?? '')
  const [askingLabel, setAskingLabel] = useState(false)
  const onlyTab = kind === 'tab' && project.tabs.length === 1 && (project.notes?.length ?? 0) > 0

  async function rename() {
    const next = label.trim()
    if (!tab || !next || next === tab.label) return setLabel(tab?.label ?? '')
    await apply((c) => renameTab(c, project.id, file, next), '탭 이름 변경')
  }

  async function showOnScreen() {
    const next = label.trim()
    if (!next) return
    if (await apply((c) => toTab(c, project.id, file, next), '화면에 표시')) setAskingLabel(false)
  }

  async function remove() {
    if (await apply((c) => removeDoc(c, project.id, file), '프로젝트에서 뺌')) navigate('/portfolio')
  }

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-muted/30 px-3 py-2 text-sm">
      <span className="font-medium">{project.title}</span>
      <div className="flex rounded-md border bg-background p-0.5">
        <button
          type="button"
          disabled={busy || kind === 'tab'}
          onClick={() => setAskingLabel(true)}
          className={cn(
            'flex items-center gap-1 rounded px-2 py-0.5 text-xs',
            kind === 'tab' ? 'bg-primary text-primary-foreground' : 'hover:bg-muted',
          )}
        >
          <Eye className="size-3.5" /> 화면에 표시
        </button>
        <button
          type="button"
          disabled={busy || kind === 'note' || onlyTab}
          title={onlyTab ? '검색만 문서가 있으면 화면 탭이 하나는 있어야 한다' : undefined}
          onClick={() => apply((c) => toNote(c, project.id, file), '검색만으로 바꿈')}
          className={cn(
            'flex items-center gap-1 rounded px-2 py-0.5 text-xs disabled:cursor-not-allowed',
            kind === 'note' ? 'bg-primary text-primary-foreground' : 'hover:bg-muted',
            onlyTab && 'opacity-50',
          )}
        >
          <Search className="size-3.5" /> 검색만
        </button>
      </div>

      {kind === 'tab' && tab && (
        <>
          <span className="text-xs text-muted-foreground">탭 이름</span>
          <Input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            onBlur={rename}
            onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
            disabled={busy}
            className="h-7 w-40 text-xs"
          />
          <Button
            variant="ghost"
            size="icon"
            className="size-7"
            aria-label="앞으로"
            disabled={busy || index === 0}
            onClick={() => apply((c) => moveTab(c, project.id, file, -1), '순서 변경')}
          >
            <ArrowUp />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="size-7"
            aria-label="뒤로"
            disabled={busy || index === project.tabs.length - 1}
            onClick={() => apply((c) => moveTab(c, project.id, file, 1), '순서 변경')}
          >
            <ArrowDown />
          </Button>
        </>
      )}

      {kind === 'note' && askingLabel && (
        <>
          <Input
            autoFocus
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') showOnScreen()
              if (e.key === 'Escape') setAskingLabel(false)
            }}
            placeholder="탭 이름"
            className="h-7 w-40 text-xs"
          />
          <Button size="sm" className="h-7 text-xs" disabled={busy || !label.trim()} onClick={showOnScreen}>
            탭으로 추가
          </Button>
          <Button size="sm" variant="ghost" className="h-7 text-xs" onClick={() => setAskingLabel(false)}>
            취소
          </Button>
        </>
      )}
      {kind === 'note' && !askingLabel && (
        <span className="text-xs text-muted-foreground">
          화면에 없다. 챗봇이 근거로 쓰면 이 프로젝트의 첫 탭을 연다.
        </span>
      )}

      <ConfirmButton
        variant="ghost"
        size="sm"
        className="ml-auto h-7 text-xs text-muted-foreground"
        disabled={busy || onlyTab}
        title="이 문서를 프로젝트에서 뺄까요?"
        description="화면과 챗봇 검색에서 빠진다. md 내용은 지우지 않아 카탈로그(JSON)에 파일명을 다시 적으면 돌아온다."
        confirmLabel="빼기"
        onConfirm={remove}
      >
        프로젝트에서 빼기
      </ConfirmButton>
    </div>
  )
}
