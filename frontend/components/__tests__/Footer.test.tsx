import { render, screen } from '@testing-library/react'
import Footer from '../Footer'

describe('Footer', () => {
  it('keeps the required compliance notice inside the footer', () => {
    render(<Footer />)

    const footer = screen.getByRole('contentinfo')
    const notice = screen.getByRole('complementary', { name: /important site information/i })

    expect(footer).toContainElement(notice)
    expect(notice).toHaveTextContent(/informational purposes only/i)
    expect(notice).toHaveTextContent(/does not sell controlled substances/i)
    expect(notice).toHaveTextContent(/licensed dispensary websites/i)
    expect(notice).toHaveTextContent(/cardholders 21\+ only/i)
    expect(document.querySelector('.compliance-banner')).not.toBeInTheDocument()
  })
})
