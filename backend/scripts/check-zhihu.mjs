// Run with Node 22+ from any directory. Uses the same search request as the backend.
import { fileURLToPath } from 'node:url'

async function check() {
  if (!process.env.OUTSEA_ZHIHU_ACCESS_SECRET) {
    try {
      process.loadEnvFile(fileURLToPath(new URL('../.env', import.meta.url)))
    } catch (error) {
      if (error.code !== 'ENOENT') throw error
    }
  }
  const secret = process.env.OUTSEA_ZHIHU_ACCESS_SECRET?.trim()
  if (!secret) throw new Error('请先在 backend/.env 填写 OUTSEA_ZHIHU_ACCESS_SECRET')

  const url = new URL('https://developer.zhihu.com/api/v1/content/zhihu_search')
  url.search = new URLSearchParams({ Query: 'i7-13700 i9-13900 视频剪辑', Count: '4' })
  const response = await fetch(url, {
    headers: {
      Authorization: 'Bearer ' + secret,
      'X-Request-Timestamp': String(Math.floor(Date.now() / 1000)),
      'Content-Type': 'application/json',
    },
    redirect: 'error',
    signal: AbortSignal.timeout(12000),
  })
  if (!response.ok) throw new Error('知乎返回 HTTP ' + response.status)
  const payload = await response.json()
  if (payload.Code !== 0) throw new Error('知乎业务错误码 ' + payload.Code)
  const items = payload.Data?.Items
  if (!Array.isArray(items)) throw new Error('知乎响应缺少结果列表')
  console.log('知乎搜索调用成功，共 ' + items.length + ' 条结果。')
  for (const item of items.slice(0, 2)) {
    console.log(item.Title, item.AuthorName, item.Url)
  }
}

check().catch(error => {
  console.error('检测未通过：', error.cause?.code ?? error.message)
  process.exitCode = 1
})
