import type { IngestResult } from '@/lib/types'

export const ingested = (r: IngestResult) =>
  `재수집 완료: 프로젝트 ${r.projects}, 문서 ${r.documents}, 섹션 ${r.sections}, 청크 ${r.chunks}`
