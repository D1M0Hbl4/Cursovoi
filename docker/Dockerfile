# PX4 SITL + Gazebo для темы 1.1
#
# Образ собирается один раз и дальше запускается без сети:
#   docker build -t px4-sitl:1.14.3 docker/
#   docker run --rm -it --net=host px4-sitl:1.14.3
#
# База — официальный dev-образ PX4: внутри gcc 11, cmake, ninja и Gazebo
# Garden (gz-sim 7), что соответствует прошивке v1.14.x.

FROM px4io/px4-dev-simulation-jammy:latest

ARG PX4_VERSION=v1.14.3
ENV PX4_DIR=/px4

# shallow-клоны не содержат тегов NuttX, а генератор версии берёт последний
# тег и падает на пустом списке. Для SITL исходники NuttX не нужны, поэтому
# убираем .git подмодуля — проверка версии его пропускает.
RUN git clone --depth 1 --branch "${PX4_VERSION}" \
        https://github.com/PX4/PX4-Autopilot.git "${PX4_DIR}" \
    && cd "${PX4_DIR}" \
    && git submodule update --init --recursive --depth 1 \
    && rm -rf platforms/nuttx/NuttX/nuttx/.git

WORKDIR ${PX4_DIR}

# сборка только бинарника SITL, без запуска симулятора
RUN make px4_sitl \
    && test -x build/px4_sitl_default/bin/px4

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENV PX4_SIM_MODEL=gz_x500
EXPOSE 14540/udp 14550/udp 14580/udp

ENTRYPOINT ["/entrypoint.sh"]
CMD ["sitl"]
