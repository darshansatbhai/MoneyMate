import { supabaseServer } from '@/lib/supabaseServer'
import DashboardClient from '@/components/DashboardClient'

// Har visit pe user ka data DB se aana chahiye, page cache nahi hona chahiye
// (guess kiya hua link pe purana data dikhna galat hoga).
export const instant = false

export default async function DashboardPage({
  params,
}: {
  params: Promise<{ token: string }>
}) {
  const { token } = await params

  // User ka naam title me dikhana hai, isliye poora row le rahe hain.
  // single() isliye kyunki token unique hai - ek se zyada row aana bug hoga.
  const { data: user, error } = await supabaseServer
    .from('users')
    .select('*')
    .eq('dashboard_token', token)
    .single()

  if (error || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-gray-100">
        <div className="max-w-md w-full rounded-lg bg-white p-8 text-center shadow-md">
          <h1 className="mb-2 text-2xl font-bold text-red-600">Link Invalid</h1>
          <p className="text-gray-600">
            This dashboard link is invalid or has expired.
          </p>
        </div>
      </div>
    )
  }

  // Data fetch client me hota hai (10s polling), server sirf pehchan verify
  // karke token pass karta hai.
  return <DashboardClient token={token} userName={user.name} />
}
