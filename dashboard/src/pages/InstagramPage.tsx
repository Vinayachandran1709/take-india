import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'

import { HelpButton } from '../components/HelpButton'
import { Sheet } from '../components/Sheet'
import { api, errorCode, errorMessage } from '../lib/api'
import { useConfirm } from '../lib/confirm'
import { useOnline } from '../lib/connection'
import { useDashboardQuery } from '../lib/useDashboardQuery'

type AutoDm = {
  id: string; media_id: string | null; media_url: string | null; words: string[]; any_comment: boolean
  service_id: string | null; dm_text: string; reply_text: string | null; is_active: boolean; sent_count: number
}
type Instagram = {
  status: 'NOT_CONNECTED' | 'CONNECTED' | 'RECONNECT'; username: string | null; store_url: string; most: number
  auto_dms: AutoDm[]; services: { id: string; title: string }[]
}
type Post = { id: string; url: string | null; picture: string | null; at: string | null }

const PATH = '/merchants/me/instagram'
const DM_TEXT = 'Hi! Thanks for your comment. You can see our times and book here: {link}'
const REPLY_TEXT = 'Sent you a DM 😊 Please check Message requests too'
const day = (value: string | null) => value
  ? new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short' }).format(new Date(value)) : 'Post'

/** What Meta added to the address after the login. It works once. */
function loginAnswer() {
  const query = new URLSearchParams(window.location.search)
  const code = query.get('code'), state = query.get('state')
  if (code && state) return { code, state }
  return query.has('error') || query.has('error_code') ? 'cancelled' as const : null
}

function Problem({ text }: { text: string }) {
  return <div className="mt-4 space-y-2">
    <p role="alert" className="text-red-700">{text}</p>
    <HelpButton/>
  </div>
}

export function InstagramPage() {
  const query = useDashboardQuery<Instagram>(PATH)
  const navigate = useNavigate()
  const confirm = useConfirm()
  const online = useOnline()
  const [answer] = useState(loginAnswer)
  const started = useRef(false)
  const [busy, setBusy] = useState(typeof answer === 'object' && answer !== null)
  const [error, setError] = useState(answer === 'cancelled' ? 'Instagram was not connected. You can try again.' : '')
  const [noAccount, setNoAccount] = useState(false)
  const [editing, setEditing] = useState<AutoDm | 'new' | null>(null)
  const page = query.data

  useEffect(() => {
    if (!answer || started.current) return
    started.current = true
    navigate('/dashboard/instagram', { replace: true })
    if (answer === 'cancelled') return
    api.post(PATH + '/connect', answer)
      .catch(failure => {
        if (errorCode(failure) === 'INSTAGRAM_NONE') setNoAccount(true)
        else setError(errorMessage(failure))
      })
      .finally(() => setBusy(false))
  }, [answer, navigate])

  async function run(work: () => Promise<unknown>) {
    if (busy || !online) return
    setBusy(true); setError('')
    try { await work() }
    catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  const connect = () => run(async () => {
    const { data } = await api.post<{ url: string }>(PATH + '/login')
    window.location.assign(data.url)
  })
  async function disconnect() {
    if ((await confirm('Disconnect Instagram? No DMs will be sent.', { accept: 'Disconnect' })).confirmed) {
      await run(() => api.delete(PATH))
    }
  }
  async function remove(item: AutoDm) {
    if ((await confirm('Delete this auto DM?', { accept: 'Delete' })).confirmed) {
      await run(() => api.delete(`${PATH}/auto-dms/${item.id}`))
    }
  }

  const connectButton = <button className="primary mt-4 w-full sm:w-auto" disabled={busy || !online} onClick={() => void connect()}>
    {busy ? 'Connecting…' : 'Connect Instagram'}
  </button>
  return <div className="mx-auto max-w-3xl">
    <h1 className="text-3xl font-bold">Instagram auto DM</h1>
    <p className="mt-2 text-sm">Somebody comments a word on your post. They get a DM with your booking link.</p>
    {query.error && <Problem text={query.error}/>}
    {!page && !query.error && <div role="status" aria-label="Loading Instagram" className="panel mt-5 h-24 animate-pulse"/>}
    {page && <>
      <section className="panel mt-5">
        {page.status === 'CONNECTED' && <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="min-w-0 break-words">Connected{page.username ? ` as @${page.username}` : ''}</h2>
            <button className="secondary min-h-11" disabled={busy || !online} onClick={() => void disconnect()}>Disconnect</button>
          </div>
          <p className="mt-3 text-sm">Comment BOOK on your post from another account to test.</p>
          <p className="mt-2 text-sm">No DM? In the Instagram app, open your message settings and switch on “Allow access to messages”.</p>
        </>}
        {page.status === 'RECONNECT' && <>
          <h2>Connect Instagram again</h2>
          <p className="mt-2">The connection ended. No DMs are sent until you connect again.</p>
          {connectButton}
        </>}
        {page.status === 'NOT_CONNECTED' && <>
          <h2>Connect Instagram</h2>
          <p className="mt-2">You need a professional Instagram account.</p>
          <p className="mt-2 text-sm">A Meta page opens. Log in with Instagram or Facebook, and choose only the Instagram account of this business.</p>
          {connectButton}
        </>}
        {noAccount && <div role="alert" className="mt-4 rounded-xl bg-[#fff8e9] p-3 text-[#614819]">
          <p>Meta did not share an Instagram account with typein. A personal account does not work. In the Instagram app, open Settings, Account type and tools, Switch to professional account.</p>
          <p className="mt-1">It is free. Then connect again here and choose your Instagram account.</p>
        </div>}
        {error && <Problem text={error}/>}
      </section>
      {(page.status === 'CONNECTED' || page.auto_dms.length > 0) && <section className="mt-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-xl font-bold">Your auto DMs</h2>
          <button className="primary min-h-11" disabled={busy || !online || page.status !== 'CONNECTED' || page.auto_dms.length >= page.most}
            onClick={() => setEditing('new')}>New auto DM</button>
        </div>
        {page.auto_dms.length === 0 && <p className="mt-3">Nothing here yet. Make your first one in a minute.</p>}
        <ul className="mt-3 space-y-3">{page.auto_dms.map(item => <li key={item.id} className="panel">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <h3 className="break-words font-bold">{item.any_comment ? 'Any comment' : item.words.join(', ')}</h3>
              <p className="mt-1 text-sm">{item.media_id
                ? item.media_url ? <a className="font-bold underline" href={item.media_url} target="_blank" rel="noreferrer">One post</a> : 'One post'
                : 'All posts and Reels'}</p>
              <p className="mt-1 text-sm">DMs sent: {item.sent_count}</p>
            </div>
            <label className="flex min-h-11 shrink-0 items-center gap-2"><input type="checkbox" role="switch" checked={item.is_active}
              disabled={busy || !online} onChange={event => {
                const is_active = event.target.checked
                void run(() => api.patch(`${PATH}/auto-dms/${item.id}`, { is_active }))
              }}/>{item.is_active ? 'On' : 'Off'}</label>
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <button className="secondary min-h-11" disabled={busy} onClick={() => setEditing(item)}>Edit</button>
            <button className="secondary min-h-11" disabled={busy || !online} onClick={() => void remove(item)}>Delete</button>
          </div>
        </li>)}</ul>
      </section>}
    </>}
    {editing && page && <Sheet title={editing === 'new' ? 'New auto DM' : 'Edit auto DM'} onClose={() => setEditing(null)}>
      <AutoDmForm item={editing === 'new' ? null : editing} page={page} onClose={() => setEditing(null)}/>
    </Sheet>}
  </div>
}

function AutoDmForm({ item, page, onClose }: { item: AutoDm | null; page: Instagram; onClose: () => void }) {
  const [id] = useState(() => item?.id ?? crypto.randomUUID())
  const [onePost, setOnePost] = useState(Boolean(item?.media_id))
  const [post, setPost] = useState<{ id: string; url: string | null } | null>(
    item?.media_id ? { id: item.media_id, url: item.media_url } : null)
  const [any, setAny] = useState(item?.any_comment ?? false)
  const [words, setWords] = useState(item && !item.any_comment ? item.words.join(', ') : 'BOOK')
  const [service, setService] = useState(item?.service_id ?? '')
  const [text, setText] = useState(item?.dm_text ?? DM_TEXT)
  const [replies, setReplies] = useState(item ? item.reply_text !== null : true)
  const [reply, setReply] = useState(item?.reply_text ?? REPLY_TEXT)
  const [active, setActive] = useState(item?.is_active ?? true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const online = useOnline()
  const posts = useDashboardQuery<Post[]>(PATH + '/media', {}, onePost && page.status === 'CONNECTED')

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const list = words.split(',').map(word => word.trim()).filter(Boolean)
    if (!any && (list.length === 0 || list.length > 5)) { setError('Add 1 to 5 words, with a comma between them.'); return }
    if (!any && list.some(word => word.length > 30)) { setError('Each word can have up to 30 letters.'); return }
    if (onePost && !post) { setError('Choose a post.'); return }
    setBusy(true); setError('')
    try {
      await api.put(`${PATH}/auto-dms/${id}`, {
        media_id: onePost ? post?.id : null, media_url: onePost ? post?.url : null,
        any_comment: any, words: any ? [] : list, service_id: service || null,
        dm_text: text, reply_text: replies ? reply : null, is_active: active,
      })
      onClose()
    } catch (failure) { setError(errorMessage(failure)); setBusy(false) }
  }

  return <form className="space-y-4" onSubmit={event => void save(event)}>
    <fieldset className="space-y-1">
      <legend className="font-semibold">Where</legend>
      <label className="flex min-h-11 items-center gap-2"><input type="radio" name="where" checked={!onePost} onChange={() => setOnePost(false)}/>All posts and Reels</label>
      <label className="flex min-h-11 items-center gap-2"><input type="radio" name="where" checked={onePost} onChange={() => setOnePost(true)}/>One post</label>
      {onePost && <>
        {posts.error && <p role="alert" className="text-red-700">{posts.error}</p>}
        {posts.loading && <p role="status">Loading your posts…</p>}
        {posts.data?.length === 0 && <p>You have no posts yet.</p>}
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">{posts.data?.map((choice, index) =>
          <button key={choice.id} type="button" aria-pressed={post?.id === choice.id} aria-label={`Post ${index + 1}, ${day(choice.at)}`}
            className={'grid aspect-square place-items-center overflow-hidden rounded-xl border-4 bg-[#edf6f1] text-sm ' +
              (post?.id === choice.id ? 'border-[#176848]' : 'border-transparent')}
            onClick={() => setPost({ id: choice.id, url: choice.url })}>
            {choice.picture ? <img src={choice.picture} alt="" loading="lazy" referrerPolicy="no-referrer" className="h-full w-full object-cover"/> : day(choice.at)}
          </button>)}</div>
      </>}
    </fieldset>
    <div>
      <label>Word<input value={words} disabled={any} maxLength={170} onChange={event => setWords(event.target.value)}/></label>
      <p className="mt-1 text-sm">Up to 5 words, with a comma between them.</p>
      <label className="flex min-h-11 items-center gap-2"><input type="checkbox" checked={any} onChange={event => setAny(event.target.checked)}/>Any comment</label>
    </div>
    <label>Link<select value={service} onChange={event => setService(event.target.value)}>
      <option value="">My store</option>
      {page.services.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
    </select></label>
    <div>
      <label>DM text<textarea required minLength={2} maxLength={900} rows={4} value={text} onChange={event => setText(event.target.value)}/></label>
      <p className="mt-1 text-sm">{'{link}'} becomes your booking link. It is always added.</p>
    </div>
    <div>
      <label className="flex min-h-11 items-center gap-2"><input type="checkbox" checked={replies} onChange={event => setReplies(event.target.checked)}/>Also reply under the comment</label>
      {replies && <label>Reply<input required maxLength={300} value={reply} onChange={event => setReply(event.target.value)}/></label>}
    </div>
    <label className="flex min-h-11 items-center gap-2"><input type="checkbox" role="switch" checked={active} onChange={event => setActive(event.target.checked)}/>{active ? 'On' : 'Off'}</label>
    {error && <Problem text={error}/>}
    <button className="primary w-full" disabled={busy || !online}>{busy ? 'Saving…' : 'Save'}</button>
  </form>
}
