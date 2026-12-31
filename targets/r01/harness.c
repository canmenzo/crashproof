#define MINIMP3_IMPLEMENTATION
#include "minimp3_ex.h"

#include <stddef.h>
#include <stdint.h>

/* Input: 1 byte seek mode, 3 bytes seek position (big endian), then the MP3 stream. */
int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    mp3dec_ex_t dec;
    mp3d_sample_t *samples;
    mp3dec_frame_info_t info;

    if (size < 4)
        return 0;
    int flags = (data[0] & 1) ? MP3D_SEEK_TO_SAMPLE : MP3D_SEEK_TO_BYTE;
    uint64_t position = ((uint32_t)data[1] << 16) | ((uint32_t)data[2] << 8) | data[3];
    if (!mp3dec_ex_open_buf(&dec, data + 4, size - 4, flags) && !mp3dec_ex_seek(&dec, position))
        for (int i = 0; i < 64; i++)
            if (!mp3dec_ex_read_frame(&dec, &samples, &info, MINIMP3_MAX_SAMPLES_PER_FRAME))
                break;
    mp3dec_ex_close(&dec);
    return 0;
}
