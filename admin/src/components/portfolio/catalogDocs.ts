import type { Catalog, CatalogProject } from '@/lib/types'

/**
 * 카탈로그의 프로젝트 문서 구성(화면 탭 / 검색만 노트)을 바꾸는 순수 함수.
 * 새 카탈로그를 돌려주고, 규칙에 어긋나면 이유를 담아 Error 를 던진다.
 * 탭 id 는 anchor(`{projectId}-{tabId}-{n}`)가 되므로 한 번 정하면 바꾸지 않는다.
 */

export class CatalogRuleError extends Error {}

/** 카탈로그를 바꿔 저장한다. 저장하면 전체를 다시 수집하고, 실패하면 서버는 아무것도 바꾸지 않는다. */
export type ApplyCatalog = (change: (catalog: Catalog) => Catalog, done?: string) => Promise<boolean>

function update(catalog: Catalog, projectId: string, change: (p: CatalogProject) => CatalogProject): Catalog {
  const projects = catalog.projects.map((p) => {
    if (p.id !== projectId) return p
    const next = change({ ...p, tabs: [...p.tabs], notes: [...(p.notes ?? [])] })
    // 노트는 첫 탭의 첫 섹션 위치를 빌린다(contracts 1장).
    if (next.notes?.length && !next.tabs.length) {
      throw new CatalogRuleError('화면 탭이 하나는 있어야 검색만 문서(노트)를 둘 수 있다.')
    }
    return next
  })
  return { ...catalog, projects }
}

const shortId = () => Date.now().toString(36)

/** 파일명에서 탭 id 를 만든다. `{projectId}-` 를 떼고 영문 소문자·숫자·`-` 만 남긴다. */
function tabIdFor(project: CatalogProject, file: string): string {
  const base = file
    .replace(/\.md$/, '')
    .replace(new RegExp(`^${project.id}-`), '')
    .toLowerCase()
    .replace(/[^a-z0-9-]+/g, '-')
    .replace(/^-+|-+$/g, '')
  const taken = new Set(project.tabs.map((t) => t.id))
  if (base && !taken.has(base)) return base
  return `doc-${shortId()}`
}

/** 화면이 옛 상태일 수 있어, 바꾸려는 최신 카탈로그에서 문서가 그 자리에 있는지 확인한다. */
function expect(found: boolean) {
  if (!found) throw new CatalogRuleError('그사이 문서 구성이 바뀌었다. 목록을 다시 확인한다.')
}

export const toNote = (catalog: Catalog, projectId: string, file: string) =>
  update(catalog, projectId, (p) => {
    expect(p.tabs.some((t) => t.file === file))
    return { ...p, tabs: p.tabs.filter((t) => t.file !== file), notes: [...p.notes!, file] }
  })

export const toTab = (catalog: Catalog, projectId: string, file: string, label: string) =>
  update(catalog, projectId, (p) => {
    expect(p.notes!.includes(file))
    return { ...p, notes: p.notes!.filter((n) => n !== file), tabs: [...p.tabs, { id: tabIdFor(p, file), label, file }] }
  })

export const renameTab = (catalog: Catalog, projectId: string, file: string, label: string) =>
  update(catalog, projectId, (p) => ({ ...p, tabs: p.tabs.map((t) => (t.file === file ? { ...t, label } : t)) }))

export const moveTab = (catalog: Catalog, projectId: string, file: string, delta: -1 | 1) =>
  update(catalog, projectId, (p) => {
    const tabs = p.tabs
    const i = tabs.findIndex((t) => t.file === file)
    const j = i + delta
    if (i < 0 || j < 0 || j >= tabs.length) return p
    ;[tabs[i], tabs[j]] = [tabs[j], tabs[i]]
    return { ...p, tabs }
  })

/** 프로젝트 목록에서만 뺀다. md 내용은 서버에 남는다. */
export const removeDoc = (catalog: Catalog, projectId: string, file: string) =>
  update(catalog, projectId, (p) => {
    expect(p.tabs.some((t) => t.file === file) || p.notes!.includes(file))
    return { ...p, tabs: p.tabs.filter((t) => t.file !== file), notes: p.notes!.filter((n) => n !== file) }
  })

/** 서버가 받는 md 파일명 최대 길이(backend `MarkdownFileName`) */
const FILE_NAME_MAX = 40

/** 새 문서를 붙인다. 파일명은 `{projectId}-doc-{시각}.md` 로 정하고, 서버가 빈 md 를 만든다. */
export function addDoc(catalog: Catalog, projectId: string, kind: 'tab' | 'note', label: string) {
  const id = `doc-${shortId()}`
  const suffix = `-${id}.md`
  // 프로젝트 id 가 길면 앞부분만 쓴다. 파일명에 허용되지 않는 문자는 `-` 로 바꾼다.
  const prefix = projectId.replace(/[^\w.-]+/g, '-').slice(0, FILE_NAME_MAX - suffix.length)
  const file = `${prefix}${suffix}`
  const next = update(catalog, projectId, (p) =>
    kind === 'tab' ? { ...p, tabs: [...p.tabs, { id, label, file }] } : { ...p, notes: [...p.notes!, file] },
  )
  return { catalog: next, file }
}
