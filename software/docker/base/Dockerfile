# Base station image (base_jazzy_ap) of the multi-USV fleet.
#
# The image used in the thesis was built interactively on top of ros:jazzy-ros-base
# and saved with `docker commit`. This Dockerfile reproduces the same contents:
# MAVROS for USV2, ardupilot_msgs (Rover-4.7.2) for the DDS interface of USV1 and
# the custom interfaces package usv_interfaces.
#
# Build from software/docker:
#   docker build -f base/Dockerfile -t base_jazzy_ap .

FROM ros:jazzy-ros-base

SHELL ["/bin/bash", "-c"]

# MAVROS (USV2) and the GeographicLib geoid data that MAVROS needs
RUN apt-get update && apt-get install -y --no-install-recommends \
        ros-jazzy-mavros \
        ros-jazzy-mavros-extras \
        ros-jazzy-geographic-msgs \
        geographiclib-tools \
    && geographiclib-get-geoids egm96-5 \
    && rm -rf /var/lib/apt/lists/*

# ardupilot_msgs from ArduPilot Rover-4.7.2 (services and topics of the ArduPilot DDS interface)
RUN mkdir -p /opt/ap_ws/src && cd /opt/ap_ws/src \
    && git clone --depth 1 --filter=blob:none --sparse -b Rover-4.7.2 \
        https://github.com/ArduPilot/ardupilot.git \
    && cd ardupilot && git sparse-checkout set Tools/ros2/ardupilot_msgs \
    && source /opt/ros/jazzy/setup.bash \
    && cd /opt/ap_ws && colcon build --packages-select ardupilot_msgs

# Custom interfaces of the fleet (Mision action, EstadoFlota and Obstaculo messages)
COPY usv_interfaces /root/ws_usv/src/usv_interfaces
RUN source /opt/ros/jazzy/setup.bash \
    && cd /root/ws_usv && colcon build --packages-select usv_interfaces

# Same workspaces as in the original image, loaded in every interactive shell
RUN echo "source /opt/ap_ws/install/setup.bash" >> /root/.bashrc \
    && echo "source /root/ws_usv/install/setup.bash" >> /root/.bashrc

WORKDIR /root
