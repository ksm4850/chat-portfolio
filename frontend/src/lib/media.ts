/** 원본(md·projects.json)의 `medias/...` 경로를 백엔드가 서빙하는 주소로 바꾼다. */
export const MEDIA_URL = '/api/v1/portfolio/medias/'

export const toPublicUrl = (src?: string) => (src && src.startsWith('medias/') ? MEDIA_URL + src.slice(7) : src)

/** md 의 `![](medias/x.mp4)` 는 이미지 대신 동영상으로 보여 준다. */
export const isVideo = (src?: string) => !!src && /\.(mp4|webm)$/i.test(src)
