import { useEffect, useMemo, useRef, useState } from 'react'
import CodeMirror, { EditorView, keymap } from '@uiw/react-codemirror'
import { json } from '@codemirror/lang-json'
import { Save } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { toastError } from '@/lib/errors'
import { ingested } from '@/components/portfolio/ingested'

const pretty = (value: unknown) => `${JSON.stringify(value, null, 2)}\n`

/** 프로필·경력·프로젝트(탭·노트 파일)·기술. 새로 가리킨 md 는 서버가 빈 문서로 만든다. */
export function CatalogEditor({ onSaved }: { onSaved: () => void }) {
  const [saved, setSaved] = useState<string | null>(null)
  const [text, setText] = useState('')
  const [saving, setSaving] = useState(false)
  const dirty = saved !== null && text !== saved

  let parseError: string | null = null
  try {
    if (dirty) JSON.parse(text)
  } catch (e) {
    parseError = (e as Error).message
  }

  const onSave = useRef(() => {})
  useEffect(() => {
    onSave.current = () => {
      if (dirty && !saving && parseError === null) save()
    }
  })
  const extensions = useMemo(
    () => [
      json(),
      EditorView.lineWrapping,
      keymap.of([{ key: 'Mod-s', preventDefault: true, run: () => (onSave.current(), true) }]),
    ],
    [],
  )

  useEffect(() => {
    api
      .getCatalog()
      .then((catalog) => {
        setSaved(pretty(catalog))
        setText(pretty(catalog))
      })
      .catch(toastError)
  }, [])

  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  async function save() {
    setSaving(true)
    try {
      const result = await api.saveCatalog(JSON.parse(text))
      setSaved(text)
      toast.success(ingested(result))
      onSaved()
    } catch (e) {
      toastError(e)
    } finally {
      setSaving(false)
    }
  }

  if (saved === null) return <Skeleton className="h-full" />

  return (
    <div className="flex min-h-0 flex-col gap-2">
      <div className="flex items-center gap-2">
        <Badge variant="outline">카탈로그</Badge>
        <span className="truncate text-sm text-muted-foreground">
          탭의 file·notes 에 새 파일명을 적으면 빈 md 가 생긴다. 빼도 md 내용은 지우지 않는다.
        </span>
        {dirty && <Badge variant="secondary">변경됨</Badge>}
        <div className="ml-auto flex gap-2">
          <Button variant="outline" size="sm" disabled={!dirty || saving} onClick={() => setText(saved)}>
            되돌리기
          </Button>
          <Button size="sm" disabled={!dirty || saving || parseError !== null} onClick={save}>
            <Save /> {saving ? '재수집 중…' : '저장 후 재수집'}
          </Button>
        </div>
      </div>
      {parseError && <p className="text-sm text-destructive">JSON 오류: {parseError}</p>}
      <CodeMirror
        value={text}
        onChange={setText}
        extensions={extensions}
        height="100%"
        className="min-h-0 flex-1 overflow-hidden rounded-lg border text-xs [&_.cm-editor]:h-full"
      />
    </div>
  )
}
