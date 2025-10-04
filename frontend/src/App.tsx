import Upload from './pages/Upload'

export default function App() {
  return (
    <div style={{ maxWidth: 880, margin: '2rem auto', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <h1>Sevita-AI (MVP)</h1>
      <p>Upload a receipt → parse → save to register. (De-identified test data only.)</p>
      <Upload />
    </div>
  )
}