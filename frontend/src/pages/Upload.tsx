import { useEffect, useState } from 'react'
import { API } from '../lib/api'
import RegisterTable from '../components/RegisterTable'

type RegisterRow = {
  id: string
  client_id: string
  ts: string
  merchant: string
  amount_cents: number
  source: string
}

export default function Upload() {
  const [clientId, setClientId] = useState('CL-001')
  const [file, setFile] = useState<File | null>(null)
  const [ts, setTs] = useState<string>(new Date().toISOString())
  const [rows, setRows] = useState<RegisterRow[]>([])
  const [loading, setLoading] = useState(false)

  const fetchRows = async () => {
    const { data } = await API.get<RegisterRow[]>('/register', { params: { client_id: clientId } })
    setRows(data)
  }

  useEffect(() => { fetchRows() }, [clientId])

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!file) return
    const form = new FormData()
    form.append('client_id', clientId)
    form.append('ts', ts)
    form.append('file', file)
    setLoading(true)
    try {
      await API.post('/receipts/upload', form, { headers: { 'Content-Type': 'multipart/form-data' } })
      await fetchRows()
      setFile(null)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <form onSubmit={onSubmit} style={{ display: 'grid', gap: 12, marginTop: 16 }}>
        <label>
          Client ID
          <input value={clientId} onChange={e => setClientId(e.target.value)} placeholder="CL-001" />
        </label>
        <label>
          Timestamp
          <input value={ts} onChange={e => setTs(e.target.value)} />
        </label>
        <label>
          Receipt image
          <input type="file" accept="image/*,.pdf" onChange={e => setFile(e.target.files?.[0] || null)} />
        </label>
        <button disabled={!file || loading}>{loading ? 'Uploading…' : 'Upload & Save'}</button>
      </form>

      <h2 style={{ marginTop: 24 }}>Register</h2>
      <RegisterTable rows={rows} />
    </div>
  )
}