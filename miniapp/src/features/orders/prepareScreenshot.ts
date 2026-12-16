// Resize phone screenshots locally before sending the bounded API payload.
export async function prepareScreenshot(file: File): Promise<string> {
  if (!['image/jpeg', 'image/png'].includes(file.type) || file.size > 8 * 1024 * 1024)
    throw new Error('Choose a PNG or JPEG screenshot up to 8 MB.')
  const url = URL.createObjectURL(file)
  try {
    const image = new Image()
    image.src = url
    await image.decode().catch(() => {
      throw new Error('The screenshot could not be read. Try a different image.')
    })
    const scale = Math.min(1, 2000 / Math.max(image.naturalWidth, image.naturalHeight))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale))
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale))
    const context = canvas.getContext('2d')
    if (!context) throw new Error('Could not prepare this screenshot. Try another image.')
    context.fillStyle = 'white'
    context.fillRect(0, 0, canvas.width, canvas.height)
    context.drawImage(image, 0, 0, canvas.width, canvas.height)
    for (const quality of [0.9, 0.8, 0.65, 0.5]) {
      const encoded = canvas.toDataURL('image/jpeg', quality).split(',')[1]
      if (encoded && encoded.length <= 699048) return encoded
    }
    throw new Error('Crop the screenshot to the transfer details and try again.')
  } finally {
    URL.revokeObjectURL(url)
  }
}
