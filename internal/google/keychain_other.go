//go:build !darwin || !cgo

package google

func systemStore() calendarStore { return nil }
func openBrowser(string) bool    { return false }
