import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { NavLink, useNavigate, useParams } from 'react-router'
import { Eye, Plus, RefreshCw, Save, Search } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { PageHeader } from '@/components/PageHeader'
import { CatalogEditor } from '@/components/portfolio/CatalogEditor'
import { addDoc, type ApplyCatalog } from '@/components/portfolio/catalogDocs'
import { DocSettings } from '@/components/portfolio/DocSettings'
import { ingested } from '@/components/portfolio/ingested'
import { MarkdownEditor } from '@/components/portfolio/MarkdownEditor'
import { MediaManager } from '@/components/portfolio/MediaManager'
import { api } from '@/lib/api'
import { toastError } from '@/lib/errors'
import { cn } from '@/lib/utils'
import type { Catalog, CatalogProject, SourceFile, SourceFileContent } from '@/lib/types'

// md 파일명은 `.md` 로 끝나므로 겹치지 않는다.
const CATALOG = 'catalog'
const MEDIA = 'media'

const navClass = ({ isActive }: { isActive: boolean }) =>
  cn('flex items-center gap-1.5 rounded-md px-2 py-1 hover:bg-muted', isActive && 'bg-muted font-medium')

const noteTitle = (f?: SourceFile) => f?.title ?? '제목 없는 문서'

export function PortfolioPage() {
  const { file } = useParams()
  const navigate = useNavigate()
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [files, setFiles] = useState<Map<string, SourceFile>>(new Map())
  const [reingesting, setReingesting] = useState(false)
  const [busy, setBusy] = useState(false)
  // 비동기 작업이 끝났을 때 사용자가 그사이 다른 문서를 열었는지 본다.
  const openFile = useRef(file)
  useEffect(() => {
    openFile.current = file
  }, [file])

  // 다시 불러오기가 겹치면 마지막에 시작한 요청의 결과만 반영한다.
  const loadSeq = useRef(0)
  const load = useCallback(() => {
    const seq = ++loadSeq.current
    return Promise.all([api.getCatalog(), api.listSourceFiles()])
      .then(([c, list]) => {
        if (seq !== loadSeq.current) return
        setCatalog(c)
        setFiles(new Map(list.map((f) => [f.file, f])))
      })
      .catch(toastError)
  }, [])
  useEffect(() => {
    load()
  }, [load])

  // 화면에 들고 있는 카탈로그가 아니라 저장 직전에 받은 최신 카탈로그에 변경을 적용한다.
  // 다시 불러오기가 끝날 때까지 다음 변경을 막아, 이전 상태로 덮어쓰지 않게 한다.
  const apply: ApplyCatalog = async (change, done) => {
    if (busy) return false
    setBusy(true)
    try {
      const result = await api.saveCatalog(change(await api.getCatalog()))
      toast.success(done ? `${done} · ${ingested(result)}` : ingested(result))
      return true
    } catch (e) {
      toastError(e)
      return false
    } finally {
      await load()
      setBusy(false)
    }
  }

  async function add(project: CatalogProject, kind: 'tab' | 'note', label: string) {
    if (!catalog) return
    const startedOn = openFile.current
    let created = ''
    const ok = await apply((c) => {
      const result = addDoc(c, project.id, kind, label)
      created = result.file
      return result.catalog
    }, '문서 추가')
    if (!ok) return
    // 검색만 문서는 목록에 제목(`# …`)으로 보이므로 이름을 첫 줄에 넣어 둔다.
    // 그사이 누가 내용을 썼으면 덮어쓰지 않는다.
    if (kind === 'note') {
      try {
        if ((await api.getSourceFile(created)).content === '') await api.saveSourceFile(created, `# ${label}\n`)
      } catch (e) {
        toastError(e)
      }
      await load()
    }
    if (openFile.current === startedOn) navigate(`/portfolio/${created}`)
  }

  async function reingest() {
    setReingesting(true)
    try {
      toast.success(ingested(await api.reingest()))
    } catch (e) {
      toastError(e)
    } finally {
      setReingesting(false)
    }
  }

  const current = file && catalog ? findDoc(catalog, file) : null

  return (
    <div className="flex h-full flex-col p-6">
      <PageHeader
        title="포트폴리오 원본"
        description="👁 화면에 탭으로 보이는 문서, 🔍 화면에 없고 챗봇 검색에만 쓰는 문서. 저장하면 방문자 화면 섹션과 'me' 캐릭터 지식을 다시 수집한다."
        actions={
          <Button variant="outline" size="sm" onClick={reingest} disabled={reingesting}>
            <RefreshCw className={cn(reingesting && 'animate-spin')} /> 전체 재수집
          </Button>
        }
      />
      <div className="mt-4 grid min-h-0 flex-1 grid-cols-[15rem_1fr] gap-4">
        <nav className="overflow-y-auto rounded-lg border p-2 text-sm">
          <NavLink to={`/portfolio/${MEDIA}`} className={navClass}>
            이미지·동영상
          </NavLink>
          <NavLink to={`/portfolio/${CATALOG}`} className={navClass}>
            카탈로그 (JSON, 고급)
          </NavLink>
          <div className="my-2 border-t" />
          {catalog === null && <Skeleton className="h-40" />}
          {catalog?.projects.map((project) => (
            <div key={project.id} className="mb-2">
              <div className="px-2 py-1 text-xs font-medium text-muted-foreground">{project.title}</div>
              {project.tabs.map((tab) => (
                <NavLink key={tab.file} to={`/portfolio/${tab.file}`} className={navClass} title="화면에 탭으로 보인다">
                  <Eye className="size-3.5 shrink-0 text-muted-foreground" />
                  <span className="truncate">{tab.label}</span>
                </NavLink>
              ))}
              {(project.notes ?? []).map((note) => (
                <NavLink key={note} to={`/portfolio/${note}`} className={navClass} title="화면에 없고 검색에만 쓴다">
                  <Search className="size-3.5 shrink-0 text-muted-foreground" />
                  <span className="truncate text-muted-foreground">{noteTitle(files.get(note))}</span>
                </NavLink>
              ))}
              <AddDoc disabled={busy} onAdd={(kind, label) => add(project, kind, label)} />
            </div>
          ))}
        </nav>
        {file === CATALOG ? (
          <CatalogEditor onSaved={load} />
        ) : file === MEDIA ? (
          <MediaManager />
        ) : file && current ? (
          <SourceEditor key={file} file={file} onSaved={load} header={
              // 저장 뒤 종류·이름·순서가 바뀌면 입력 상태를 새로 잡는다.
              <DocSettings
                key={`${current.kind}:${current.index}:${current.project.tabs[current.index]?.label ?? ''}`}
                {...current}
                busy={busy}
                apply={apply}
              />
            } />
        ) : file && catalog ? (
          <p className="text-sm text-muted-foreground">카탈로그에 없는 문서다. 왼쪽에서 다시 고른다.</p>
        ) : (
          <p className="text-sm text-muted-foreground">왼쪽에서 문서를 고른다. 아래 + 로 새 문서를 붙인다.</p>
        )}
      </div>
    </div>
  )
}

function findDoc(catalog: Catalog, file: string) {
  for (const project of catalog.projects) {
    const index = project.tabs.findIndex((t) => t.file === file)
    if (index >= 0) return { project, file, kind: 'tab' as const, index }
    if (project.notes?.includes(file)) return { project, file, kind: 'note' as const, index: -1 }
  }
  return null
}

function AddDoc({ disabled, onAdd }: { disabled: boolean; onAdd: (kind: 'tab' | 'note', label: string) => void }) {
  const [open, setOpen] = useState(false)
  const [label, setLabel] = useState('')
  const submit = (kind: 'tab' | 'note') => {
    const name = label.trim()
    if (!name) return
    onAdd(kind, name)
    setLabel('')
    setOpen(false)
  }

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="flex w-full items-center gap-1.5 rounded-md px-2 py-1 text-xs text-muted-foreground hover:bg-muted"
      >
        <Plus className="size-3.5" /> 문서 추가
      </button>
    )
  }
  return (
    <div className="space-y-1.5 rounded-md border p-2">
      <Input
        autoFocus
        value={label}
        onChange={(e) => setLabel(e.target.value)}
        onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}
        placeholder="이름 (탭 이름이나 문서 제목)"
        className="h-7 text-xs"
      />
      <div className="flex gap-1">
        <Button size="sm" className="h-7 flex-1 text-xs" disabled={disabled || !label.trim()} onClick={() => submit('tab')}>
          <Eye /> 화면 탭
        </Button>
        <Button
          size="sm"
          variant="outline"
          className="h-7 flex-1 text-xs"
          disabled={disabled || !label.trim()}
          onClick={() => submit('note')}
        >
          <Search /> 검색만
        </Button>
      </div>
    </div>
  )
}

function SourceEditor({ file, header, onSaved }: { file: string; header: ReactNode; onSaved: () => void }) {
  const [source, setSource] = useState<SourceFileContent | null>(null)
  const [content, setContent] = useState('')
  const [saving, setSaving] = useState(false)
  const dirty = source !== null && content !== source.content

  useEffect(() => {
    api
      .getSourceFile(file)
      .then((s) => {
        setSource(s)
        setContent(s.content)
      })
      .catch(toastError)
  }, [file])

  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  async function save() {
    setSaving(true)
    try {
      const result = await api.saveSourceFile(file, content)
      setSource((s) => s && { ...s, content })
      toast.success(ingested(result))
      // 목록의 제목(`# …`)이 바뀌었을 수 있다.
      onSaved()
    } catch (e) {
      toastError(e)
    } finally {
      setSaving(false)
    }
  }

  if (!source) return <Skeleton className="h-full" />

  return (
    <div className="flex min-h-0 flex-col gap-2">
      {header}
      <div className="flex items-center gap-2">
        <Badge variant="outline">{source.file}</Badge>
        {dirty && <Badge variant="secondary">변경됨</Badge>}
        <div className="ml-auto flex gap-2">
          <Button variant="outline" size="sm" disabled={!dirty || saving} onClick={() => setContent(source.content)}>
            되돌리기
          </Button>
          <Button size="sm" disabled={!dirty || saving} onClick={save}>
            <Save /> {saving ? '재수집 중…' : '저장 후 재수집'}
          </Button>
        </div>
      </div>
      <MarkdownEditor
        value={content}
        onChange={setContent}
        onSave={() => {
          if (dirty && !saving) save()
        }}
        uploadDir={source.projectId}
      />
    </div>
  )
}
