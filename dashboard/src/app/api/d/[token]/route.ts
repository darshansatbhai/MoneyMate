import { NextResponse } from 'next/server'
import { supabaseServer } from '@/lib/supabaseServer'

// Dashboard 10 second pe khud refresh hota hai. Agar cache lag gaya to user
// ko purana data dikhega, isliye har response me no-store bhejte hain.

/**
 * Ek user ka data uske dashboard token se deta hai.
 *
 * Ye route server pe chalta hai, isi liye browser ko Supabase key ki zarurat
 * nahi padti aur anon role RLS se locked reh sakta hai. Token hi "password"
 * hai - jo link rakhta hai wahi data dekh sakta hai.
 *
 * (Cache Components on hai next.config.ts me, GET handler already request
 * time pe chalta hai, isliye `dynamic` export ki zarurat nahi.)
 */
export async function GET(
  _request: Request,
  { params }: { params: Promise<{ token: string }> }
) {
  const { token } = await params

  // Token uuid hai (~36 chars). Bekaar lamba/chhota string DB tak bhejne ka
  // matlab nahi - seedha 404 dete hain.
  if (!token || token.length < 8 || token.length > 64) {
    return NextResponse.json({ error: 'Invalid link' }, { status: 404 })
  }

  // maybeSingle isliye, kyunki token galat ho to error nahi - bas data null
  // aata hai, aur hum khud decide karte hain kya jawab dena hai.
  const { data: user, error: userError } = await supabaseServer
    .from('users')
    .select('id')
    .eq('dashboard_token', token)
    .maybeSingle()

  if (userError || !user) {
    // Invalid aur "user nahi mila" ka ek hi jawab rakha hai, taaki koi token
    // guess karke ye pata na kar sake ki kaunsa token exist karta hai.
    return NextResponse.json({ error: 'Invalid link' }, { status: 404 })
  }

  const { data: transactions, error } = await supabaseServer
    .from('transactions')
    .select('*')
    .eq('user_id', user.id)
    .order('created_at', { ascending: false }) // latest sabse upar

  if (error) {
    return NextResponse.json({ error: 'Could not load transactions' }, { status: 500 })
  }

  return NextResponse.json({ transactions: transactions ?? [] })
}
