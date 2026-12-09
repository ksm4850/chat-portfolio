import { useCallback, useEffect, useState } from 'react'
import { NavLink, useParams } from 'react-router'
import { RefreshCw, Save } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { PageHeader } from '@/components/PageHeader'
import { CatalogEditor } from '@/components/portfolio/CatalogEditor'
import { ingested } from '@/components/portfolio/ingested'
import { MarkdownEditor } from '@/components/portfolio/MarkdownEditor'
import { MediaManager } from '@/components/portfolio/MediaManager'
import { api } from '@/lib/api'
import { toastError } from '@/lib/errors'
import { cn } from '@/lib/utils'
import type { SourceFile, SourceFileContent } from '@/lib/types'

// md 파일명은 `.md` 로 끝나므로 겹치지 않는다.
const CATALOG = 'catalog'
const MEDIA = 'media'

const fileLabel = (f: SourceFile) => (f.kind === 'note' ? `노트 · ${f.file}` : f.tabLabel)

export function PortfolioPage() {
  const { file } = useParams()
  const [files, setFiles] = useState<SourceFile[] | null>(null)
  const [reingesting, setReingesting] = useState(false)

  const loadFiles = useCallback(() => {
    api.listSourceFiles().then(setFiles).catch(toastError)
  }, [])
  useEffect(loadFiles, [loadFiles])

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

  const projects = new Map<string, SourceFile[]>()
  for (const f of files ?? []) projects.set(f.projectTitle, [...(projects.get(f.projectTitle) ?? []), f])

  return (
    <div className="flex h-full flex-col p-6">
      <PageHeader
        title="포트폴리오 원본"
        description="DB 에 둔 카탈로그와 탭·노트 md. 저장하면 방문자 화면 섹션과 'me' 캐릭터 지식을 다시 수집한다."
        actions={
          <Button variant="outline" size="sm" onClick={reingest} disabled={reingesting}>
            <RefreshCw className={cn(reingesting && 'animate-spin')} /> 전체 재수집
          </Button>
        }
      />
      <div className="mt-4 grid min-h-0 flex-1 grid-cols-[14rem_1fr] gap-4">
        <nav className="overflow-y-auto rounded-lg border p-2 text-sm">
          {[
            [CATALOG, '카탈로그 (JSON)'],
            [MEDIA, '이미지·동영상'],
          ].map(([to, label]) => (
            <NavLink
              key={to}
              to={`/portfolio/${to}`}
              className={({ isActive }) => cn('block rounded-md px-2 py-1 hover:bg-muted', isActive && 'bg-muted font-medium')}
            >
              {label}
            </NavLink>
          ))}
          <div className="my-2 border-t" />
          {files === null && <Skeleton className="h-40" />}
          {[...projects].map(([project, tabs]) => (
            <div key={project} className="mb-2">
              <div className="px-2 py-1 text-xs font-medium text-muted-foreground">{project}</div>
              {tabs.map((f) => (
                <NavLink
                  key={f.file}
                  to={`/portfolio/${f.file}`}
                  className={({ isActive }) =>
                    cn('block rounded-md px-2 py-1 hover:bg-muted', isActive && 'bg-muted font-medium')
                  }
                >
                  {fileLabel(f)}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        {file === CATALOG ? (
          <CatalogEditor onSaved={loadFiles} />
        ) : file === MEDIA ? (
          <MediaManager />
        ) : file ? (
          <SourceEditor key={file} file={file} />
        ) : (
          <p className="text-sm text-muted-foreground">왼쪽에서 카탈로그·미디어나 탭·노트를 고른다.</p>
        )}
      </div>
    </div>
  )
}

function SourceEditor({ file }: { file: string }) {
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
    } catch (e) {
      toastError(e)
    } finally {
      setSaving(false)
    }
  }

  if (!source) return <Skeleton className="h-full" />

  return (
    <div className="flex min-h-0 flex-col gap-2">
      <div className="flex items-center gap-2">
        <Badge variant="outline">{source.file}</Badge>
        <span className="truncate text-sm text-muted-foreground">
          {source.projectTitle} › {source.kind === 'note' ? '노트 (화면에 없고 챗봇만 쓴다)' : source.tabLabel}
        </span>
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
