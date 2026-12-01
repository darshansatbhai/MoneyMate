/**
 * Browser (client-side) Supabase client — sirf anon/public key use hoti hai.
 *
 * Abhi dashboard ka data server route (/api/d/<token>) deta hai, isliye ye
 * client kahin import nahi hota. Aage koi client-side realtime/query feature
 * chahiye to yahi use karo — service key kabhi browser me nahi jaani chahiye.
 */

"use client"
import { createClient } from '@supabase/supabase-js'

export const supabaseClient = createClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL!,
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!
)
