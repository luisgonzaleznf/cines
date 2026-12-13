//go:build darwin && cgo

package google

/*
#cgo LDFLAGS: -framework AppKit -framework Security -framework Foundation
#include <stdlib.h>
#include <Security/Security.h>

OSStatus calendarRead(void **bytes, int *length);
OSStatus calendarWrite(const void *bytes, int length, int create);
OSStatus calendarRemove(void);
int calendarOpenBrowser(const char *url);
*/
import "C"

import (
	"fmt"
	"unsafe"
)

type macKeychain struct{}

func systemStore() calendarStore { return macKeychain{} }

func keychainError(status C.OSStatus) error {
	if status == C.errSecSuccess {
		return nil
	}
	return fmt.Errorf("no se pudo acceder al llavero de macOS (código %d)", status)
}

func (macKeychain) read() ([]byte, error) {
	var data unsafe.Pointer
	var n C.int
	status := C.calendarRead(&data, &n)
	if status == C.errSecItemNotFound {
		return nil, nil
	}
	if err := keychainError(status); err != nil {
		return nil, err
	}
	defer C.free(data)
	return C.GoBytes(data, n), nil
}

func (macKeychain) write(data []byte, create bool) error {
	var add C.int
	if create {
		add = 1
	}
	return keychainError(C.calendarWrite(unsafe.Pointer(&data[0]), C.int(len(data)), add))
}

func (macKeychain) remove() error {
	status := C.calendarRemove()
	if status == C.errSecItemNotFound {
		return nil
	}
	return keychainError(status)
}

func openBrowser(address string) bool {
	url := C.CString(address)
	defer C.free(unsafe.Pointer(url))
	return C.calendarOpenBrowser(url) != 0
}
