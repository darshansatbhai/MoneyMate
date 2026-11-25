import { NextResponse } from 'next/server'
import { supabaseServer } from '@/lib/supabaseServer'

// Cache Components are enabled in next.config.ts: GET handlers already run at
// request time there, so a `dynamic` export is intentionally omitted.
const NO_STORE = { 'Cache-Control': 'no-store' }

/**
 * Returns one user's transactions for their dashboard token.
 * Runs on the server, so the browser never needs a Supabase key and the
 * anon role can stay locked out by RLS.
 */
export async function GET(
  _request: Request,
  { params }: { params: Promise<{ token: string }> }
) {
  const { token } = await params

  if (!token || token.length < 8 || token.length > 64) {
    return NextResponse.json({ error: 'Invalid link' }, { status: 404, headers: NO_STORE })
  }

  const { data: user, error: userError } = await supabaseServer
    .from('users')
    .select('id')
    .eq('dashboard_token', token)
    .maybeSingle()

  if (userError || !user) {
    return NextResponse.json({ error: 'Invalid link' }, { status: 404, headers: NO_STORE })
  }

  const { data: transactions, error } = await supabaseServer
    .from('transactions')
    .select('*')
    .eq('user_id', user.id)
    .order('created_at', { ascending: false })

  if (error) {
    return NextResponse.json(
      { error: 'Could not load transactions' },
      { status: 500, headers: NO_STORE }
    )
  }

  return NextResponse.json({ transactions: transactions ?? [] }, { headers: NO_STORE })
}
