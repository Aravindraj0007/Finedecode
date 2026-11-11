// Browser helpers for sending voice notes and playing spoken answers.

/** Reads a File/Blob as base64 (done in chunks so large recordings do not overflow the stack). */
export async function fileToBase64(file) {
  const bytes = new Uint8Array(await file.arrayBuffer())
  let binary = ''
  for (let index = 0; index < bytes.length; index += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(index, index + 0x8000))
  }
  return btoa(binary)
}

/** Turns audio_base64 from the chat response into a playable object URL ('' if none). */
export function audioUrlFromResponse(data) {
  if (!data?.audio_base64) return ''
  const bytes = Uint8Array.from(atob(data.audio_base64), (character) => character.charCodeAt(0))
  return URL.createObjectURL(new Blob([bytes], { type: data.audio_content_type || 'audio/wav' }))
}
