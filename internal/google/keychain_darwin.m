//go:build darwin && cgo

#import <AppKit/NSWorkspace.h>
#import <Foundation/NSData.h>
#import <Foundation/NSValue.h>
#import <Foundation/NSURL.h>
#import <Security/Security.h>

// Use the user's default keychain. This works for a standalone CLI without
// a signed application bundle or a shared keychain access group.
static NSDictionary *calendarItem(void) {
    return @{(id)kSecClass: (id)kSecClassGenericPassword,
             (id)kSecAttrService: @"cines.local.cines.google-calendar",
             (id)kSecAttrAccount: @"primary"};
}

OSStatus calendarRead(void **bytes, int *length) {
    @autoreleasepool {
        NSMutableDictionary *query = [calendarItem() mutableCopy];
        query[(id)kSecReturnData] = @YES;
        query[(id)kSecMatchLimit] = (id)kSecMatchLimitOne;
        CFTypeRef result = NULL;
        OSStatus status = SecItemCopyMatching((CFDictionaryRef)query, &result);
        [query release];
        if (status != errSecSuccess) return status;
        NSData *data = (NSData *)result;
        if (data.length == 0 || data.length > 65536) {
            CFRelease(result);
            return errSecDecode;
        }
        *length = (int)data.length;
        *bytes = malloc(*length);
        if (*bytes) [data getBytes:*bytes length:*length];
        CFRelease(result);
        return *bytes ? errSecSuccess : errSecAllocate;
    }
}

OSStatus calendarWrite(const void *bytes, int length, int create) {
    @autoreleasepool {
        NSData *data = [NSData dataWithBytes:bytes length:length];
        NSDictionary *query = calendarItem();
        if (!create) {
            // Refresh must never recreate a deleted item.
            return SecItemUpdate((CFDictionaryRef)query,
                                 (CFDictionaryRef)@{(id)kSecValueData: data});
        }
        NSMutableDictionary *item = [query mutableCopy];
        item[(id)kSecAttrLabel] = @"CINES · Google Calendar";
        item[(id)kSecValueData] = data;
        OSStatus status = SecItemAdd((CFDictionaryRef)item, NULL);
        [item release];
        return status;
    }
}

OSStatus calendarRemove(void) {
    @autoreleasepool {
        return SecItemDelete((CFDictionaryRef)calendarItem());
    }
}

int calendarOpenBrowser(const char *url) {
    @autoreleasepool {
        NSURL *address = [NSURL URLWithString:[NSString stringWithUTF8String:url]];
        return address && [[NSWorkspace sharedWorkspace] openURL:address];
    }
}
