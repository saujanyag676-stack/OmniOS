import { invoke, isTauri } from '@tauri-apps/api/core'

type Session = { port: number; token: string }
let session: Promise<Session> | undefined
export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  let base = '/api'
  const headers = new Headers(options.headers)
  headers.set('X-OmniOS-Client', 'workspace')
  if (options.body) headers.set('Content-Type', 'application/json')
  if (isTauri()) {
    session ??= invoke<Session>('workspace_session').catch((error) => {
      session = undefined
      throw new Error(String(error))
    })
    const connection = await session
    base = 'http://127.0.0.1:' + connection.port + '/api'
    headers.set('Authorization', 'Bearer ' + connection.token)
  }
  const response = await fetch(base + path, { ...options, headers })
  const isJson = response.headers
    .get('content-type')
    ?.includes('application/json')
  if (
    response.ok &&
    ['image/png', 'application/zip'].includes(
      response.headers.get('content-type') || '',
    )
  ) {
    return (await response.blob()) as T
  }
  const result =
    response.status === 204
      ? null
      : isJson
        ? await response.json()
        : await response.text()
  if (!response.ok) {
    const detail = result?.detail
    const message = Array.isArray(detail)
      ? detail
          .map((item) => item.loc.slice(1).join('.') + ' ' + item.msg)
          .join(', ')
      : detail
    throw new Error(
      typeof message === 'string'
        ? message
        : 'Request failed (' + response.status + ')',
    )
  }
  return result as T
}
