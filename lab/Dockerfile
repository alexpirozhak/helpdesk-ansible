# Образ «віртуального сервера» для лабораторного стенда:
# Ubuntu 24.04 + systemd (init) + OpenSSH. Ansible працює з ним так само,
# як із фізичним або хмарним сервером — через SSH.
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    container=docker

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      systemd systemd-sysv dbus openssh-server sudo python3 python3-apt \
      ca-certificates iproute2 iputils-ping less \
 && apt-get clean && rm -rf /var/lib/apt/lists/* \
 # вимикаємо юніти systemd, які не мають сенсу всередині контейнера
 && rm -f /lib/systemd/system/sysinit.target.wants/systemd-firstboot.service \
          /lib/systemd/system/sysinit.target.wants/systemd-udevd* \
          /lib/systemd/system/sockets.target.wants/systemd-udevd* \
          /lib/systemd/system/getty.target.wants/* \
 && systemctl mask systemd-udevd.service systemd-udev-trigger.service getty.target console-getty.service \
 && systemctl enable ssh.service

# службовий користувач, від імені якого працює Ansible (вхід лише за ключем)
COPY ssh/id_ed25519.pub /tmp/ansible.pub
RUN useradd --create-home --shell /bin/bash ansible \
 && install -d -m 700 -o ansible -g ansible /home/ansible/.ssh \
 && install -m 600 -o ansible -g ansible /tmp/ansible.pub /home/ansible/.ssh/authorized_keys \
 && rm /tmp/ansible.pub \
 && echo "ansible ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/ansible && chmod 440 /etc/sudoers.d/ansible \
 && sed -i 's/^#\?PasswordAuthentication.*/PasswordAuthentication no/' /etc/ssh/sshd_config

STOPSIGNAL SIGRTMIN+3
CMD ["/lib/systemd/systemd"]
