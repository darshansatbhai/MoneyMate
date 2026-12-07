/**
 * Dashboard ka "Download PDF" statement.
 *
 * Pehle ye ~200 lines DashboardClient ke andar thi, jisse component padhna
 * mushkil ho raha tha. UI se related kuch nahi hai - sirf ek PDF file banake
 * download karana hai, isliye alag file me rakha hai.
 *
 * jspdf aur jspdf-autotable dynamic import se load hote hain: dono bhaari
 * libraries hain aur sirf tab chahiye jab user download dabaye, warna pehle
 * page load pe hi bundle bhaari ho jaata.
 */

import type { CellHookData } from 'jspdf-autotable'

export type StatementRow = {
  created_at: string
  amount: number | string
  type: string // expense | income | lent | borrowed | settle_paid | settle_received
  category: string
  person?: string
  note?: string
}

type StatementTotals = {
  income: number
  expense: number
}

// Dashboard ke theme ke rang (landing site se match karte hain)
const PRIMARY = [31, 28, 24] as [number, number, number] // #1F1C18
const ACCENT = [42, 171, 238] as [number, number, number] // #2AABEE
const BEIGE = [243, 241, 237] as [number, number, number] // #F3F1ED
const TEXT_GRAY = [126, 120, 112] as [number, number, number] // #7E7870

const CREDIT_TYPES = ['income', 'borrowed', 'settle_received']

async function loadLogo(): Promise<string | null> {
  // Logo ko data URL me badal ke dete hain, kyunki jsPDF URL se image
  // fetch nahi karta - usko base64 chahiye.
  try {
    const res = await fetch('/assets/img/logo-128.png')
    const blob = await res.blob()
    return await new Promise((resolve) => {
      const reader = new FileReader()
      reader.onloadend = () => resolve(reader.result as string)
      reader.readAsDataURL(blob)
    })
  } catch {
    // Logo na mile to PDF fir bhi banega, sirf header me icon nahi hoga.
    return null
  }
}

export async function downloadStatementPdf({
  userName,
  rows,
  totals,
}: {
  userName: string
  rows: StatementRow[]
  totals: StatementTotals
}): Promise<void> {
  const logoData = await loadLogo()

  const [{ default: jsPDF }, { default: autoTable }] = await Promise.all([
    import('jspdf'),
    import('jspdf-autotable'),
  ])

  const doc = new jsPDF()

  // ---------- header ----------
  doc.setFillColor(...BEIGE)
  doc.rect(0, 0, 210, 30, 'F')

  if (logoData) {
    doc.addImage(logoData, 'PNG', 14, 8, 14, 14)
  }

  const brandX = logoData ? 32 : 14
  doc.setTextColor(...PRIMARY)
  doc.setFontSize(24)
  doc.setFont('times', 'bold')
  doc.text('Money', brandX, 18)

  const moneyWidth = doc.getTextWidth('Money ')
  doc.setTextColor(...ACCENT)
  doc.setFont('times', 'italic')
  doc.text('Mate', brandX + moneyWidth, 18)

  doc.setTextColor(...TEXT_GRAY)
  doc.setFontSize(9)
  doc.setFont('helvetica', 'normal')
  doc.text('Dashboard Statement', 196, 18, { align: 'right' })

  doc.setTextColor(...PRIMARY)
  doc.setFontSize(16)
  doc.setFont('helvetica', 'bold')
  doc.text('STATEMENT OF ACCOUNT', 14, 45)

  // ---------- account holder box ----------
  doc.setFillColor(255, 255, 255)
  doc.setDrawColor(...BEIGE)
  doc.roundedRect(14, 50, 90, 35, 3, 3, 'FD')

  doc.setFontSize(9)
  doc.setTextColor(...TEXT_GRAY)
  doc.text('ACCOUNT HOLDER', 18, 58)

  doc.setTextColor(...PRIMARY)
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(12)
  doc.text(userName.toUpperCase(), 18, 64)

  doc.setFontSize(9)
  doc.setFont('helvetica', 'normal')
  doc.setTextColor(...TEXT_GRAY)
  doc.text('Statement Date:', 18, 72)
  doc.text('Period Covered:', 18, 78)

  doc.setTextColor(...PRIMARY)
  doc.text(new Date().toLocaleDateString('en-IN'), 45, 72)
  doc.text('All Time', 45, 78)

  // ---------- net balance box (dashboard ka dark card) ----------
  doc.setFillColor(...PRIMARY)
  doc.roundedRect(110, 50, 86, 35, 3, 3, 'F')

  doc.setTextColor(255, 255, 255)
  doc.setFont('helvetica', 'bold')
  doc.text('NET BALANCE', 114, 58)

  doc.setFontSize(14)
  doc.text(`Rs. ${(totals.income - totals.expense).toFixed(2)}`, 114, 66)

  doc.setFontSize(9)
  doc.setFont('helvetica', 'normal')
  doc.text('Total Credits:', 114, 78)
  doc.setTextColor(16, 185, 129) // green
  doc.text(`+Rs. ${totals.income.toFixed(2)}`, 140, 78)

  doc.setTextColor(255, 255, 255)
  doc.text('Total Debits:', 114, 83)
  doc.setTextColor(239, 68, 68) // red
  doc.text(`-Rs. ${totals.expense.toFixed(2)}`, 140, 83)

  // ---------- transactions table ----------
  const tableColumn = ['Date', 'Description', 'Credit (Rs.)', 'Debit (Rs.)', 'Balance (Rs.)']

  // UI newest-first dikhata hai, par running balance purani date se shuru hota
  // hai - isliye reverse karke oldest-first rows banate hain.
  const chronological = [...rows].reverse()
  let runningBalance = 0

  const tableRows = chronological.map((tx) => {
    const isCredit = CREDIT_TYPES.includes(tx.type)
    const amount = Number(tx.amount)

    runningBalance += isCredit ? amount : -amount

    let description = `${tx.type.charAt(0).toUpperCase() + tx.type.slice(1)} - ${tx.category}`
    if (tx.person || tx.note) {
      description += `\n${tx.person ? `[${tx.person}] ` : ''}${tx.note ?? ''}`
    }

    return [
      new Date(tx.created_at).toLocaleDateString('en-IN'),
      description,
      isCredit ? amount.toFixed(2) : '-',
      isCredit ? '-' : amount.toFixed(2),
      runningBalance.toFixed(2),
    ]
  })

  tableRows.push(['', '--- End of Statement ---', '', '', ''])

  const lastRowIndex = tableRows.length - 1

  autoTable(doc, {
    head: [tableColumn],
    body: tableRows,
    startY: 90,
    theme: 'grid',
    styles: { fontSize: 9, cellPadding: 4, font: 'helvetica' },
    headStyles: {
      fillColor: BEIGE,
      textColor: PRIMARY,
      lineColor: [230, 230, 230],
      lineWidth: 0.1,
      fontStyle: 'bold',
    },
    alternateRowStyles: { fillColor: [252, 251, 250] },
    columnStyles: {
      2: { halign: 'right', textColor: [16, 185, 129] }, // credit
      3: { halign: 'right', textColor: [239, 68, 68] }, // debit
      4: { halign: 'right', fontStyle: 'bold' }, // balance
    },
    didParseCell: (data: CellHookData) => {
      // Last row ek "end of statement" line hai - usko halka aur centered rakho
      if (data.row.index === lastRowIndex) {
        data.cell.styles.halign = 'center'
        data.cell.styles.fontStyle = 'italic'
        data.cell.styles.textColor = [150, 150, 150]
      }
      // Khaali credit/debit cell ka "-" halka dikhe, amount jaisa dark nahi
      if (data.section === 'body' && data.row.index !== lastRowIndex) {
        if (data.column.index === 2 && data.cell.raw === '-') {
          data.cell.styles.textColor = [200, 200, 200]
        }
        if (data.column.index === 3 && data.cell.raw === '-') {
          data.cell.styles.textColor = [200, 200, 200]
        }
      }
    },
    didDrawPage: (data: { pageNumber: number }) => {
      // Har page pe footer + page number
      const pageCount = (doc.internal as unknown as { getNumberOfPages: () => number }).getNumberOfPages()

      doc.setFillColor(...BEIGE)
      doc.rect(0, 280, 210, 17, 'F')
      doc.setTextColor(...TEXT_GRAY)
      doc.setFontSize(9)
      doc.setFont('helvetica', 'normal')

      doc.text(
        '© 2026 Money Mate. All rights reserved. Made with heart for Telegram.',
        14,
        289
      )
      doc.text(`Page ${data.pageNumber} of ${pageCount}`, 196, 289, { align: 'right' })
    },
  })

  doc.save(`MoneyMate_Statement_${userName.replace(/\s+/g, '_')}.pdf`)
}
