import { useRef, useState, type FormEvent } from 'react'
import { api, errorMessage } from '../lib/api'
import type { Merchant, MerchantPhoto, Photo, Service } from '../lib/types'
import { useDashboardQuery } from '../lib/useDashboardQuery'

type Purpose = MerchantPhoto['purpose']

export function PhotoPicker({ purpose, serviceId, photo, label, onSaved, mayAdd = true }: {
  purpose: Purpose; serviceId?: string; photo?: Photo; label: string; mayAdd?: boolean
  onSaved: () => void | Promise<unknown>
}) {
  const picker = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  async function upload(file?: File) {
    if (!file || busy) return
    setBusy(true); setMessage('')
    const data = new FormData()
    data.set('file', file)
    data.set('purpose', purpose)
    if (serviceId) data.set('service_id', serviceId)
    try { await api.post('/merchants/me/media', data); await onSaved() }
    catch (failure) { setMessage(errorMessage(failure)) }
    finally { setBusy(false); if (picker.current) picker.current.value = '' }
  }
  async function remove() {
    if (!photo || busy) return
    setBusy(true); setMessage('')
    try { await api.delete('/merchants/me/media/' + photo.id); await onSaved() }
    catch (failure) { setMessage(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  return <div className="space-y-2">
    {photo && <img src={photo.thumb_url} alt={label} className="max-h-32 w-auto rounded-xl" />}
    <input ref={picker} type="file" aria-label={label + ' file'} accept="image/jpeg,image/png,image/webp"
      hidden onChange={event => void upload(event.target.files?.[0])} />
    <div className="flex flex-wrap gap-2">
      {mayAdd && <button type="button" className="secondary min-h-11" disabled={busy}
        onClick={() => picker.current?.click()}>{busy ? 'Uploading…' : photo ? 'Replace' : 'Add photo'}</button>}
      {photo && <button type="button" className="secondary min-h-11" disabled={busy}
        onClick={() => void remove()}>Remove</button>}
    </div>
    {message && <p role="alert" className="text-sm text-red-700">{message}</p>}
  </div>
}

export function ProfilePhotos({ merchant, onSaved }: {
  merchant: Merchant; onSaved: (merchant: Merchant) => void
}) {
  const photos = useDashboardQuery<MerchantPhoto[]>('/merchants/me/media')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  async function reload() {
    photos.reload()
    const { data } = await api.get<Merchant>('/merchant/me')
    onSaved(data)
  }
  async function saveLinks(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    setBusy(true); setMessage('')
    try {
      const { data } = await api.patch<Merchant>('/merchant/me', {
        logo_url: String(values.get('logo_url') ?? '').trim() || null,
        cover_image_url: String(values.get('cover_image_url') ?? '').trim() || null,
      })
      onSaved(data); photos.reload(); setMessage('Image links saved.')
    } catch (failure) { setMessage(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  return <section className="panel mt-7">
    <h2>Logo and cover</h2>
    <div className="mt-4 grid gap-4 sm:grid-cols-2">
      <div><h3 className="mb-2 font-semibold">Logo</h3><PhotoPicker label="Logo" purpose="LOGO"
        onSaved={reload} photo={photos.data?.find(item => item.purpose === 'LOGO')} /></div>
      <div><h3 className="mb-2 font-semibold">Cover</h3><PhotoPicker label="Cover" purpose="COVER"
        onSaved={reload} photo={photos.data?.find(item => item.purpose === 'COVER')} /></div>
    </div>
    {photos.error && <p role="alert" className="mt-3 text-sm text-red-700">{photos.error}</p>}
    <details className="mt-4"><summary className="cursor-pointer">Use an image link instead</summary>
      <form onSubmit={saveLinks} className="mt-3 grid gap-3">
        <label>Logo image URL<input name="logo_url" type="url" maxLength={500}
          key={merchant.logo_url} defaultValue={merchant.logo_url ?? ''} /></label>
        <label>Cover image URL<input name="cover_image_url" type="url" maxLength={500}
          key={merchant.cover_image_url} defaultValue={merchant.cover_image_url ?? ''} /></label>
        <button className="secondary min-h-11" disabled={busy}>{busy ? 'Saving…' : 'Save image links'}</button>
      </form>
    </details>
    {message && <p role="status" className="mt-3 text-sm">{message}</p>}
  </section>
}

export function ServicePhotos({ service, onSaved }: {
  service: Service; onSaved: () => Promise<unknown>
}) {
  const photos = service.photos ?? []
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  async function makeMain(photo: Photo) {
    setBusy(true); setMessage('')
    try {
      await api.put('/merchants/me/services/' + service.id + '/photos/order',
        { ids: [photo.id, ...photos.filter(item => item.id !== photo.id).map(item => item.id)] })
      await onSaved()
    } catch (failure) { setMessage(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  return <section className="mt-4 grid gap-3 border-t border-[#dce4df] pt-4">
    <h4 className="font-semibold">Photos ({photos.length} of 4)</h4>
    <p className="text-sm">Use your own work. Ask the customer before you use a photo that shows them.</p>
    {photos.map((photo, index) => <div key={photo.id} className="grid gap-2">
      <PhotoPicker label={service.title + ', photo ' + (index + 1)} photo={photo}
        purpose="SERVICE" serviceId={service.id} mayAdd={false} onSaved={onSaved} />
      {index > 0 && <button type="button" className="secondary min-h-11" disabled={busy}
        onClick={() => void makeMain(photo)}>Make main photo</button>}
    </div>)}
    {photos.length < 4 && <PhotoPicker label={service.title + ', new photo'} purpose="SERVICE"
      serviceId={service.id} onSaved={onSaved} />}
    {message && <p role="alert" className="text-sm text-red-700">{message}</p>}
  </section>
}
