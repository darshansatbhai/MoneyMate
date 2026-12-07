import { supabaseServer } from '@/lib/supabaseServer'
import DashboardClient from '@/components/DashboardClient'
import Link from 'next/link'

// Har visit pe user ka data DB se aana chahiye, page cache nahi hona chahiye
// (guess kiya hua link pe purana data dikhna galat hoga).
export const instant = false

function Notice({ title, body }: { title: string, body: string }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-100 p-4">
      <div className="text-center p-8 bg-white rounded-xl shadow-lg max-w-md w-full border border-gray-100">
        <div className="w-12 h-12 bg-indigo-100 text-indigo-600 rounded-full flex items-center justify-center mx-auto mb-4 font-bold text-xl">
          📊
        </div>
        <h1 className="text-2xl font-bold text-gray-900 mb-2">{title}</h1>
        <p className="text-gray-600 text-sm mb-6">{body}</p>
        <Link
          href="/d/demo"
          className="inline-block w-full py-2.5 px-4 bg-indigo-600 hover:bg-indigo-700 text-white font-medium rounded-lg text-sm transition-colors shadow-sm"
        >
          Explore Demo Dashboard 🚀
        </Link>
      </div>
    </div>
  )
}

export default async function DashboardPage({
  params,
}: {
  params: Promise<{ token: string }>
}) {
  const { token } = await params

  // Demo account: DB ke bina poora dashboard, taaki link share karke dikha sakein.
  if (token === 'demo') {
    return <DashboardClient token="demo" userName="Darshan (Demo)" isDemo />
  }

  // JSX ko try/catch ke andar banane se React errors catch nahi hote, isliye pehle
  // sirf data fetch karte hain aur render neeche alag se hota hai.
  let userRow: { name: string } | null = null
  let dbUnreachable = false
  try {
    // User ka naam title me dikhana hai, isliye poora row le rahe hain.
    // single() isliye kyunki token unique hai - ek se zyada row aana bug hoga.
    const { data, error } = await supabaseServer
      .from('users')
      .select('*')
      .eq('dashboard_token', token)
      .single()

    if (!error && data) userRow = data
  } catch {
    dbUnreachable = true
  }

  if (dbUnreachable) {
    return (
      <Notice
        title="Database Unreachable"
        body="Supabase server is not reachable right now. You can preview all features in demo mode."
      />
    )
  }

  if (!userRow) {
    return (
      <Notice
        title="Token Not Found or Paused"
        body="Could not find an active user for this token, or the Supabase project is paused."
      />
    )
  }

  // Data fetch client me hota hai (10s polling), server sirf pehchan verify
  // karke token pass karta hai.
  return <DashboardClient token={token} userName={userRow.name} />
}
