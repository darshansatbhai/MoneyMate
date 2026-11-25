import { supabaseServer } from '@/lib/supabaseServer'
import DashboardClient from '@/components/DashboardClient'


export const instant = false


export default async function DashboardPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  const { data, error } = await supabaseServer
    .from('users')
    .select('*')
    .eq('dashboard_token', token)
    .single()

  if (error || !data) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-gray-100">
        <div className="text-center p-8 bg-white rounded-lg shadow-md max-w-md w-full">
          <h1 className="text-2xl font-bold text-red-600 mb-2">Link Invalid</h1>
          <p className="text-gray-600">This dashboard link is invalid or has expired.</p>
        </div>
      </div>
    )
  }

  return <DashboardClient token={token} userName={data.name} />
}
