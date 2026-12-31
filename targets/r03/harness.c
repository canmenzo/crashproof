#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "core_mqtt_serializer.h"

static void read_all(const void *bytes, size_t count)
{
    static volatile uint8_t sink;
    for (size_t i = 0; bytes && i < count; i++)
        sink = ((const uint8_t *)bytes)[i];
}

/* Input: one MQTT 5 packet as a broker sends it: type byte, remaining length, body. */
int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    MQTTPacketInfo_t packet = {0};
    MQTTConnectionProperties_t connect;
    MQTTReasonCodeInfo_t reason = {0};
    MQTTPublishInfo_t publish = {0};
    uint16_t id = 0;
    bool present = false;

    if (MQTT_ProcessIncomingPacketTypeAndLength(data, &size, &packet) != MQTTSuccess)
        return 0;
    if (packet.headerLength > size || packet.remainingLength > size - packet.headerLength)
        return 0;
    /* The body gets a heap buffer of exactly its length, so reading past it is seen. */
    uint8_t *body = malloc(packet.remainingLength);
    memcpy(body, data + packet.headerLength, packet.remainingLength);
    packet.pRemainingData = body;
    (void)MQTT_InitConnect(&connect);

    if (packet.type == MQTT_PACKET_TYPE_CONNACK) {
        (void)MQTT_DeserializeConnAck(&packet, &present, NULL, &connect);
    } else if ((packet.type & 0xF0U) == MQTT_PACKET_TYPE_PUBLISH) {
        if (MQTT_DeserializePublish(&packet, &id, &publish, NULL, connect.maxPacketSize, 100) == MQTTSuccess) {
            read_all(publish.pTopicName, publish.topicNameLength);
            read_all(publish.pPayload, publish.payloadLength);
        }
    } else if (packet.type == MQTT_PACKET_TYPE_DISCONNECT) {
        if (MQTT_DeserializeDisconnect(&packet, connect.maxPacketSize, &reason, NULL) == MQTTSuccess)
            read_all(reason.reasonCode, reason.reasonCodeLength);
    } else if (MQTT_DeserializeAck(&packet, &id, &reason, NULL, &connect) == MQTTSuccess) {
        read_all(reason.reasonCode, reason.reasonCodeLength);
    }
    free(body);
    return 0;
}
