let responder: ((identity: number) => Promise<boolean>) | undefined

export function registerPinGate(handler: (identity: number) => Promise<boolean>) {
  responder = handler
  return () => { if (responder === handler) responder = undefined }
}

export function requestPin(identity: number) {
  return responder?.(identity) ?? Promise.resolve(false)
}
