#ifndef MOUSESYS_H
#define MOUSESYS_H
typedef struct {
    unsigned char packet[5];
    unsigned int length;
} MouseDecoder;

typedef struct {
    int dx, dy;
    unsigned int down;
} MouseFrame;

static int signed_byte(unsigned char value)
{
    return value < 128 ? value : (int)value - 256;
}

static int mouse_decode(MouseDecoder *decoder, unsigned char byte, MouseFrame *frame)
{
    unsigned char *packet = decoder->packet;
    if (decoder->length == 0 && (byte & 0xf8) != 0x80)
        return 0;
    packet[decoder->length++] = byte;
    if (decoder->length < 5)
        return 0;
    decoder->length = 0;
    frame->dx = signed_byte(packet[1]) + signed_byte(packet[3]);
    frame->dy = -signed_byte(packet[2]) - signed_byte(packet[4]);
    frame->down = (~packet[0]) & 7;
    return 1;
}
#endif
