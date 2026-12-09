import { useEffect, useRef, useState } from 'react'
import { Copy, Trash2, Upload } from 'lucide-react'
import { toast } from 'sonner'
import { ConfirmButton } from '@/components/ConfirmButton'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { api } from '@/lib/api'
import { toastError } from '@/lib/errors'
import { MEDIA_URL } from '@/lib/media'
import type { MediaFile } from '@/lib/types'

const ACCEPT = '.png,.jpg,.jpeg,.gif,.webp,.mp4,.webm'
const VIDEO = /\.(mp4|webm)$/i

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
        const path = dir ? `${dir}/${file.name}` : file.name
        if (files?.some((f) => f.path === path) && !confirm(`${path} 를 덮어쓸까요?`)) continue
        await api.uploadMedia(path, file)
        toast.success(`업로드: medias/${path}`)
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
    const snippet = VIDEO.test(path) ? `medias/${path}` : `![](medias/${path})`
    navigator.clipboard.writeText(snippet).then(() => toast.success(`복사: ${snippet}`), toastError)
  }

  return (
    <div className="flex min-h-0 flex-col gap-3">
      <div className="flex items-center gap-2">
        <span className="text-sm text-muted-foreground">medias/</span>
        <Input value={folder} onChange={(e) => setFolder(e.target.value)} className="h-8 w-40" placeholder="폴더" />
        <input ref={input} type="file" accept={ACCEPT} multiple hidden onChange={(e) => upload(e.target.files)} />
        <Button size="sm" disabled={uploading} onClick={() => input.current?.click()}>
          <Upload /> {uploading ? '업로드 중…' : '업로드'}
        </Button>
        <span className="text-xs text-muted-foreground">같은 경로는 덮어쓴다. 파일당 30MB까지.</span>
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
                <TableHead className="w-24">크기</TableHead>
                <TableHead className="w-24" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {files.map((f) => (
                <TableRow key={f.path}>
                  <TableCell>
                    {VIDEO.test(f.path) ? (
                      <video src={MEDIA_URL + f.path} className="h-12 w-20 rounded object-cover" muted />
                    ) : (
                      <img src={MEDIA_URL + f.path} alt="" loading="lazy" className="h-12 w-20 rounded object-cover" />
                    )}
                  </TableCell>
                  <TableCell className="font-mono text-xs">medias/{f.path}</TableCell>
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
                        description="md·카탈로그에서 가리키고 있으면 화면에서 깨진 이미지로 보인다."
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
