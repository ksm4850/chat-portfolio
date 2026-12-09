import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import CodeMirror, { EditorView, keymap, type ReactCodeMirrorRef } from '@uiw/react-codemirror'
import { markdown, markdownLanguage } from '@codemirror/lang-markdown'
import { languages } from '@codemirror/language-data'
import { Bold, Code, Heading2, Heading3, ImagePlus, Link, List, ListOrdered, Quote } from 'lucide-react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { api } from '@/lib/api'
import { toastError } from '@/lib/errors'
import { MEDIA_ACCEPT, MEDIA_MAX_BYTES, isMediaFile, isVideo, toMediaUrl } from '@/lib/media'

/** 선택 영역을 감싼다. 선택이 없으면 `placeholder` 를 넣고 그 부분을 선택한다. */
function wrap(view: EditorView, before: string, after: string, placeholder: string) {
  const { from, to } = view.state.selection.main
  const text = view.state.sliceDoc(from, to) || placeholder
  view.dispatch({
    changes: { from, to, insert: `${before}${text}${after}` },
    selection: { anchor: from + before.length, head: from + before.length + text.length },
  })
  view.focus()
}

/** 선택한 줄마다 앞에 `prefix` 를 붙인다. 이미 붙어 있으면 뗀다. */
function prefixLines(view: EditorView, prefix: string | ((n: number) => string)) {
  const { state } = view
  const { from, to } = state.selection.main
  const first = state.doc.lineAt(from).number
  const last = state.doc.lineAt(to).number
  const changes = []
  for (let n = first; n <= last; n++) {
    const line = state.doc.line(n)
    const mark = typeof prefix === 'string' ? prefix : prefix(n - first + 1)
    changes.push(
      line.text.startsWith(mark)
        ? { from: line.from, to: line.from + mark.length, insert: '' }
        : { from: line.from, insert: mark },
    )
  }
  view.dispatch({ changes })
  view.focus()
}

/** 줄 머리의 제목 기호를 `marks` 로 바꾼다. 같은 수준이면 뗀다. */
function heading(view: EditorView, marks: string) {
  const line = view.state.doc.lineAt(view.state.selection.main.head)
  const current = line.text.match(/^#{1,6}\s+/)?.[0] ?? ''
  const insert = current.trim() === marks ? '' : `${marks} `
  view.dispatch({ changes: { from: line.from, to: line.from + current.length, insert } })
  view.focus()
}

function ToolButton({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button type="button" variant="ghost" size="icon" className="size-7" aria-label={label} onClick={onClick}>
          {children}
        </Button>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}

export function MarkdownEditor({
  value,
  onChange,
  onSave,
  uploadDir,
}: {
  value: string
  onChange: (value: string) => void
  onSave: () => void
  /** 붙여넣기·끌어 놓기·버튼으로 올린 파일을 둘 `medias/` 아래 폴더 */
  uploadDir: string
}) {
  const editor = useRef<ReactCodeMirrorRef>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const [uploading, setUploading] = useState(0)
  // 확장은 한 번만 만들되 최신 콜백을 부르게 ref 로 넘긴다.
  const latest = useRef({ onSave, uploadDir })
  useEffect(() => {
    latest.current = { onSave, uploadDir }
  })

  async function upload(view: EditorView, files: File[], at: number) {
    const accepted = files.filter((file) => {
      if (!isMediaFile(file)) toast.error(`올릴 수 없는 형식: ${file.name}`)
      else if (file.size > MEDIA_MAX_BYTES) toast.error(`30MB 를 넘는다: ${file.name}`)
      else return true
      return false
    })
    if (!accepted.length) return
    // 업로드가 끝날 때까지 자리표시를 넣어 두고, 끝나면 그 글자를 찾아 바꾼다.
    const marks = accepted.map((file) => `![업로드 중 ${file.name} ${crypto.randomUUID().slice(0, 6)}…]()`)
    view.dispatch({ changes: { from: at, insert: marks.map((m) => `${m}\n`).join('') } })
    setUploading((n) => n + accepted.length)
    await Promise.all(
      accepted.map(async (file, i) => {
        let replacement = ''
        try {
          const saved = await api.uploadMedia(latest.current.uploadDir, file)
          // 저장 이름은 서버가 정하므로 원래 파일명은 alt 로 남긴다. macOS 한글 이름(NFD)은 NFC 로.
          const alt = file.name.normalize('NFC').replace(/\.[^.]+$/, '')
          replacement = `![${alt}](medias/${saved.path})`
        } catch (e) {
          toastError(e)
        } finally {
          setUploading((n) => n - 1)
        }
        const from = view.state.doc.toString().indexOf(marks[i])
        if (from === -1) return
        const to = from + marks[i].length + (replacement ? 0 : 1)
        view.dispatch({ changes: { from, to, insert: replacement } })
      }),
    )
  }

  const extensions = useMemo(
    () => [
      markdown({ base: markdownLanguage, codeLanguages: languages }),
      EditorView.lineWrapping,
      keymap.of([
        {
          key: 'Mod-s',
          preventDefault: true,
          run: () => {
            latest.current.onSave()
            return true
          },
        },
      ]),
      EditorView.domEventHandlers({
        paste(event, view) {
          const files = [...(event.clipboardData?.files ?? [])]
          if (!files.length) return false
          event.preventDefault()
          upload(view, files, view.state.selection.main.head)
          return true
        },
        drop(event, view) {
          const files = [...(event.dataTransfer?.files ?? [])]
          if (!files.length) return false
          event.preventDefault()
          const at = view.posAtCoords({ x: event.clientX, y: event.clientY }) ?? view.state.selection.main.head
          upload(view, files, view.state.doc.lineAt(at).from)
          return true
        },
      }),
    ],
    // upload 는 view 와 ref 만 쓰므로 다시 만들 필요가 없다.
    [],
  )

  function run(action: (view: EditorView) => void) {
    const view = editor.current?.view
    if (view) action(view)
  }

  return (
    <div className="grid min-h-0 flex-1 grid-cols-2 gap-3">
      <div className="flex min-h-0 flex-col overflow-hidden rounded-lg border">
        <div className="flex items-center gap-0.5 border-b bg-muted/40 px-1 py-0.5">
          <ToolButton label="제목 2 (##)" onClick={() => run((v) => heading(v, '##'))}>
            <Heading2 />
          </ToolButton>
          <ToolButton label="제목 3 (###)" onClick={() => run((v) => heading(v, '###'))}>
            <Heading3 />
          </ToolButton>
          <ToolButton label="굵게" onClick={() => run((v) => wrap(v, '**', '**', '굵게'))}>
            <Bold />
          </ToolButton>
          <ToolButton label="목록" onClick={() => run((v) => prefixLines(v, '- '))}>
            <List />
          </ToolButton>
          <ToolButton label="번호 목록" onClick={() => run((v) => prefixLines(v, (n) => `${n}. `))}>
            <ListOrdered />
          </ToolButton>
          <ToolButton label="인용" onClick={() => run((v) => prefixLines(v, '> '))}>
            <Quote />
          </ToolButton>
          <ToolButton label="코드" onClick={() => run((v) => wrap(v, '`', '`', 'code'))}>
            <Code />
          </ToolButton>
          <ToolButton label="링크" onClick={() => run((v) => wrap(v, '[', '](https://)', '링크'))}>
            <Link />
          </ToolButton>
          <ToolButton label="이미지·동영상 올리기" onClick={() => fileInput.current?.click()}>
            <ImagePlus />
          </ToolButton>
          <input
            ref={fileInput}
            type="file"
            accept={MEDIA_ACCEPT}
            multiple
            hidden
            onChange={(e) => {
              const view = editor.current?.view
              if (view && e.target.files) upload(view, [...e.target.files], view.state.selection.main.head)
              e.target.value = ''
            }}
          />
          <span className="ml-auto pr-2 text-xs text-muted-foreground">
            {uploading > 0 ? `업로드 중 ${uploading}개…` : `붙여넣기·끌어 놓기로 올리면 medias/${uploadDir}/ 에 저장`}
          </span>
        </div>
        <CodeMirror
          ref={editor}
          value={value}
          onChange={onChange}
          extensions={extensions}
          height="100%"
          className="min-h-0 flex-1 overflow-hidden text-sm [&_.cm-editor]:h-full"
          basicSetup={{ foldGutter: false, highlightActiveLineGutter: false }}
        />
      </div>
      <div className="min-h-0 overflow-y-auto rounded-lg border p-4">
        <MarkdownPreview>{value}</MarkdownPreview>
      </div>
    </div>
  )
}

/** 방문자 화면(frontend Markdown.tsx)과 같은 규칙으로 그린다. */
export function MarkdownPreview({ children }: { children: string }) {
  return (
    <article className="prose prose-sm max-w-none prose-img:rounded-lg prose-img:border">
      <Markdown
        remarkPlugins={[remarkGfm]}
        components={{
          img: ({ src, alt }) =>
            isVideo(src as string) ? (
              <video src={toMediaUrl(src as string)} controls muted preload="metadata" className="rounded-lg border" />
            ) : (
              <img src={toMediaUrl(src as string)} alt={alt ?? ''} loading="lazy" />
            ),
        }}
      >
        {children}
      </Markdown>
    </article>
  )
}
