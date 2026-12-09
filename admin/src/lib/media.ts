/** 원본(md·projects.json)의 `medias/...` 경로를 백엔드가 서빙하는 주소로 바꾼다. */
export const MEDIA_URL = '/api/v1/portfolio/medias/'

export const toMediaUrl = (src?: string) => (src && src.startsWith('medias/') ? MEDIA_URL + src.slice(7) : src)

export const isVideo = (src?: string) => !!src && /\.(mp4|webm)$/i.test(src)

/** 백엔드 MEDIA_EXTENSIONS, MEDIA_MAX_BYTES 와 같다. */
export const MEDIA_ACCEPT = '.png,.jpg,.jpeg,.gif,.webp,.mp4,.webm'
export const MEDIA_MAX_BYTES = 30 * 1024 * 1024
export const isMediaFile = (file: File) =>
  MEDIA_ACCEPT.split(',').some((ext) => file.name.toLowerCase().endsWith(ext))
