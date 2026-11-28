import { createClient } from '@supabase/supabase-js'

/**
 * Server-side Supabase client.
 *
 * Service key use hoti hai, isliye ye file sirf server components aur route
 * handlers me import honi chahiye - client component me kabhi nahi, warna key
 * browser tak chali jaayegi. Isi wajah se file ka naam supabaseServer hai.
 */
export const supabaseServer = createClient(
  process.env.SUPABASE_URL!,
  process.env.SUPABASE_SERVICE_KEY!
)
