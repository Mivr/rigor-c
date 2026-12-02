#include "ascii_text.h"

#include "buffer.h"

bool ascii_require(struct pyaccess access, struct text bytes)
{
    for (size_t i = 0; i < bytes.length; i++) {
        if (((unsigned char)bytes.bytes[i] & 0x80) != 0) {
            struct buffer message;
            buffer_start(&message, access.arena);
            buffer_add_string(&message, "'ascii' codec can't decode byte 0x");
            buffer_add_hex(&message, (unsigned char)bytes.bytes[i], 2);
            buffer_add_string(&message, " in position ");
            buffer_add_unsigned(&message, i);
            buffer_add_string(&message, ": ordinal not in range(128)");
            return pyaccess_raise(access, "UnicodeDecodeError", buffer_text(&message));
        }
    }
    return true;
}
