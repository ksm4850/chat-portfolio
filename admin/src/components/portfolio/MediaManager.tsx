import { useEffect, useRef, useState } from 'react'
import { Copy, Trash2, Upload } from 'lucide-react'
import { toast } from 'sonner'
import { ConfirmButton } from '@/components/ConfirmButton'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { api } from '@/lib/api'
import { toastError } from '@/lib/errors'
import { MEDIA_ACCEPT, MEDIA_MAX_BYTES, MEDIA_URL, isVideo } from '@/lib/media'
import type { MediaFile } from '@/lib/types'

const size = (bytes: number) =>
  bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`

/** md·카탈로그에서는 `medias/{path}` 로 가리킨다. */
export function MediaManager() {
  const [files, setFiles] = useState<MediaFile[] | null>(null)
  const [folder, setFolder] = useState('play')
  const [uploading, setUploading] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  const load = () => api.listMedia().then(setFiles).catch(toastError)
  useEffect(() => {
    load()
  }, [])

  async function upload(selected: FileList | null) {
    if (!selected?.length) return
    const dir = folder.trim().replace(/^\/+|\/+$/g, '')
    setUploading(true)
    try {
      for (const file of selected) {
        if (file.size > MEDIA_MAX_BYTES) {
          toast.error(`30MB 를 넘는다: ${file.name}`)
          continue
        }
        const saved = await api.uploadMedia(dir, file)
        toast.success(`업로드: medias/${saved.path}`)
      }
    } catch (e) {
      toastError(e)
    } finally {
      setUploading(false)
      if (input.current) input.current.value = ''
      load()
    }
  }

  async function remove(path: string) {
    try {
      await api.deleteMedia(path)
      toast.success(`삭제: medias/${path}`)
      load()
    } catch (e) {
      toastError(e)
    }
  }

  function copy(path: string) {
    const snippet = `![](medias/${path})`
    navigator.clipboard.writeText(snippet).then(() => toast.success(`복사: ${snippet}`), toastError)
  }

  return (
    <div className="flex min-h-0 flex-col gap-3">
      <div className="flex items-center gap-2">
        <span className="text-sm text-muted-foreground">medias/</span>
        <Input value={folder} onChange={(e) => setFolder(e.target.value)} className="h-8 w-40" placeholder="폴더" />
        <input ref={input} type="file" accept={MEDIA_ACCEPT} multiple hidden onChange={(e) => upload(e.target.files)} />
        <Button size="sm" disabled={uploading} onClick={() => input.current?.click()}>
          <Upload /> {uploading ? '업로드 중…' : '업로드'}
        </Button>
        <span className="text-xs text-muted-foreground">이름은 서버가 날짜-내용 해시로 정하고, 같은 내용은 한 번만 저장한다. 파일당 30MB까지.</span>
      </div>
      {files === null ? (
        <Skeleton className="h-40" />
      ) : (
        <div className="min-h-0 flex-1 overflow-y-auto rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-24">미리보기</TableHead>
                <TableHead>경로</TableHead>
                <TableHead>쓰는 곳</TableHead>
                <TableHead className="w-24">크기</TableHead>
                <TableHead className="w-24" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {files.map((f) => (
                <TableRow key={f.path}>
                  <TableCell>
                    {isVideo(f.path) ? (
                      <video src={MEDIA_URL + f.path} className="h-12 w-20 rounded object-cover" muted />
                    ) : (
                      <img src={MEDIA_URL + f.path} alt="" loading="lazy" className="h-12 w-20 rounded object-cover" />
                    )}
                  </TableCell>
                  <TableCell className="font-mono text-xs">medias/{f.path}</TableCell>
                  <TableCell className="text-xs">
                    {f.references.length ? (
                      f.references.map((r) => (r === 'catalog' ? '카탈로그' : r)).join(', ')
                    ) : (
                      <Badge variant="secondary">쓰는 곳 없음</Badge>
                    )}
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">{size(f.size)}</TableCell>
                  <TableCell>
                    <div className="flex justify-end gap-1">
                      <Button variant="ghost" size="icon" aria-label="md 경로 복사" onClick={() => copy(f.path)}>
                        <Copy />
                      </Button>
                      <ConfirmButton
                        variant="ghost"
                        size="icon"
                        aria-label="삭제"
                        title={`medias/${f.path} 를 지울까요?`}
                        description={
                          f.references.length
                            ? `${f.references.join(', ')} 에서 쓰고 있다. 지우면 화면에서 깨진 이미지로 보인다.`
                            : '어디에서도 쓰지 않는 파일이다.'
                        }
                        onConfirm={() => remove(f.path)}
                      >
                        <Trash2 />
                      </ConfirmButton>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  )
}
