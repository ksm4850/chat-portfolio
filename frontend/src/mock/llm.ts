import type { Source } from '@/lib/types'

export type Piece = { kind: 'text'; text: string } | { kind: 'show'; anchor: string; quote?: string }

const MAX_MARKER_LENGTH = 200
const MARKER = /^show:([\w-]+)(?:\|([\s\S]+))?$/

/** contracts/README.md 5장 "서버 변환 규칙" 참고 구현. 델타 경계에서 잘린 표시도 처리한다. */
export function createMarkerParser() {
  let buffer = ''

  function feed(delta: string): Piece[] {
    buffer += delta
    const out: Piece[] = []
    while (buffer) {
      const open = buffer.indexOf('[[')
      if (open === -1) {
        const keep = buffer.endsWith('[') ? 1 : 0
        const text = buffer.slice(0, buffer.length - keep)
        if (text) out.push({ kind: 'text', text })
        buffer = buffer.slice(buffer.length - keep)
        break
      }
      if (open > 0) {
        out.push({ kind: 'text', text: buffer.slice(0, open) })
        buffer = buffer.slice(open)
        continue
      }
      const close = buffer.indexOf(']]')
      if (close === -1) {
        if (buffer.length <= MAX_MARKER_LENGTH) break
        out.push({ kind: 'text', text: '[[' })
        buffer = buffer.slice(2)
        continue
      }
      const match = MARKER.exec(buffer.slice(2, close).trim())
      buffer = buffer.slice(close + 2)
      if (match) out.push({ kind: 'show', anchor: match[1], quote: match[2]?.trim() || undefined })
      else console.warn('[mock] 무효한 위치 표시를 버림')
    }
    return out
  }

  function flush(): Piece[] {
    const text = buffer
    buffer = ''
    return text ? [{ kind: 'text', text }] : []
  }

  return { feed, flush }
}

// content/sample 의 anchor·quote 를 쓴다. quote 는 backend tests/modules/portfolio/test_markdown.py 가 검증한다.
const SCRIPTS: { match: RegExp; answer: string }[] = [
  {
    match: /인프라|swarm|traefik|nginx|배포/i,
    answer:
      '예전에는 어느 서버에 어떤 서비스를 둘지 사람이 직접 정했습니다.' +
      '[[show:infra-overview-1|어느 서비스를 어느 서버에 둘지 사람이 리소스 여유를 보고 직접 정하는 수동 배치]] ' +
      '그래서 Swarm 으로 서버를 묶고, 서버마다 따로 띄우던 Nginx를 Traefik 하나로 합쳤습니다.' +
      '[[show:infra-overview-2|서버마다 각자 운영하던 Nginx를 없애고]] ' +
      '그 뒤로는 새 서비스 배포가 설정 파일 하나로 끝납니다.[[show:infra-overview-3]]',
  },
  {
    match: /방화벽|워커|nats|토폴로지/i,
    answer:
      '워커에는 인바운드 포트를 열 수 없었습니다.' +
      '[[show:relay-decisions-2|워커에는 인바운드 포트를 열 수 없었다]] ' +
      '그래서 서버가 워커로 접속하는 대신 방향을 뒤집어 런타임 통신을 전부 NATS 위에서 처리했습니다.' +
      '[[show:relay-decisions-2|방향을 뒤집어 런타임 통신을 전부 NATS 위에서 처리]]',
  },
  {
    match: /아무거나|소개|대표|어떤 일|뭐 했|무슨 일/,
    answer:
      '가장 최근에는 기기 이벤트를 모으는 데이터 수집 플랫폼을 만들었습니다.' +
      '[[show:platform-overview-1|기기 이벤트를 수집하고 연구자가 대시보드에서 참여자와 자료를 관리하는 예시 플랫폼]] ' +
      '그 전에는 방화벽 뒤 워커에 실험을 전달하는 릴레이 서비스를 맡았습니다.[[show:relay-overview-1]]',
  },
]

export function mockAnswer(question: string, sources: (Source & { quote?: string })[]): string {
  const script = SCRIPTS.find((s) => s.match.test(question))
  if (script) return script.answer

  const [top, second] = sources
  if (!top?.location) {
    return '해당 내용은 제가 정리해 둔 자료에는 없습니다. 프로젝트나 기술 경험에 대해 물어봐 주시면 관련 화면과 함께 설명드리겠습니다.'
  }
  const marker = (s: typeof top) => `[[show:${s.location!.anchor}${s.quote ? `|${s.quote}` : ''}]]`
  let answer = `관련 내용은 '${top.title.split(' > ')[0]}'에 정리해 두었습니다. ${top.snippet.slice(0, 60)}…${marker(top)} `
  if (second?.location) answer += `함께 보시면 좋은 부분도 열어 드리겠습니다.${marker(second)}`
  return answer
}

/** LLM 스트림처럼 불규칙한 크기의 조각으로 나눈다. 위치 표시가 조각 경계에서 잘리는 경우도 생긴다. */
export function* llmDeltas(answer: string) {
  let i = 0
  while (i < answer.length) {
    const size = 1 + Math.floor(Math.random() * 5)
    yield answer.slice(i, i + size)
    i += size
  }
}
