sa_docker
=========

[![Build Status](https://travis-ci.org/softasap/sa-docker.svg?branch=master)](https://travis-ci.org/softasap/sa-docker)
[![Build Status](https://github.com/softasap/sa-docker/workflows/CI/badge.svg?event=push)](https://github.com/softasap/sa-docker/actions?query=workflow%3ACI)

Installs basic docker packages (via Omnibus installer) & optional docker-compose

Example of usage (all parameters are optional)

Simple

```YAML
  roles:
    - {
        role: "sa_docker"
      }
```


Advanced (all params optional):


```YAML
  roles:
    - {
        role: "sa_docker",
        option_install_docker_compose: true,
        docker_compose_venv_directory: /home/slavko/venv/dockerenv
      }
```


Many networks, small ones (docker-compose farms)
----------------------------------

By default dockerd allows only ~31 bridge networks. For hosts running many
docker-compose stacks with a few containers each, configure daemon address
pools — pool `size` caps addresses per network, leftover bits give the
network count. **The role ships pools active by default**: `10.0.0.0/8`
carved into /27s (32 addresses, 30 usable hosts — ~29 after the bridge
gateway — per network, up to 524 288 networks). Override or opt out below.

| size | subnet | addresses per network | usable hosts | networks from /8 |
|------|--------|----------------------:|-------------:|-----------------:|
| 27   | /27    | 32                    | 30           | 524 288          |
| 28   | /28    | 16                    | 14           | 1 048 576        |
| 29   | /29    | 8                     | 6            | 2 097 152        |
| 30   | /30    | 4                     | 2            | 4 194 304        |
| 26   | /26    | 64                    | 62           | 131 072          |
| 25   | /25    | 128                   | 126          | 262 144          |
| 24   | /24    | 256                   | 254          | 65 536           |
| 23   | /23    | 512                   | 510          | 32 768           |
| 22   | /22    | 1 024                 | 1 022        | 16 384           |
| 21   | /21    | 2 048                 | 2 046        | 8 192            |
| 20   | /20    | 4 096                 | 4 094        | 4 096            |
| 19   | /19    | 8 192                 | 8 190        | 2 048            |
| 18   | /18    | 16 384                | 16 382       | 1 024            |
| 17   | /17    | 32 768                | 32 766       | 512              |
| 16   | /16    | 65 536                | 65 534       | 256              |

(size 27–30 = compose-farm recipes, one tiny stack per network; larger
networks like the /16 row are the traefik-public shape — usually created as
explicit-subnet networks outside the pools.)

```YAML
  roles:
    - role: "sa_docker"   # pools active by default: 10.0.0.0/8, size 27
```

Tune the recipe or opt out entirely:

```YAML
  roles:
    - {
        role: "sa_docker",
        docker_default_address_pools:
          [
            { base: "10.0.0.0/8", size: 28 }  # or [] to opt out
          ]
      }
```

- `docker_default_address_pools` — **on by default** (`10.0.0.0/8`, size 27).
  Set to `[]` to opt out: the role then never touches
  `/etc/docker/daemon.json` (existing hand-written config is safe).
- `docker_daemon_config` — free-form extra daemon.json settings, merged in.
- Pool base must NOT overlap host LANs, or explicit subnets created outside
  the pools (dockerd refuses overlaps). Upgrading a host that never opted in
  will now write daemon.json and restart docker once — set `[]` first if
  that is not wanted.

Web exposure via traefik: keep one LARGE network outside the pools — create
`traefik-public` with an explicit subnet (e.g. `172.28.0.0/16`, ~65k hosts)
and expose your stacks through [softasap/sa-traefik](https://github.com/softasap/sa-traefik)
(attach services to the external `traefik-public` network + `traefik.enable=true`).

Scenario `molecule/smallnetworks` proves the default recipe end-to-end on a
standalone libvirt machine: pools active, 40 pool-allocated /27 networks,
large traefik-public, whoami stacks routed by traefik. Run with
`make molecule-smallnetworks` (requires vagrant + vagrant-libvirt).


Usage with ansible galaxy workflow
----------------------------------

If you installed the sa_docker  role using the command


`
   ansible-galaxy install softasap.sa_docker
`

the role will be available in the folder library/sa_docker

Please adjust the path accordingly.

```YAML

     - {
         role: "softasap.sa_docker"
       }

```



Copyright and license
---------------------

Code licensed under the [BSD 3 clause] (https://opensource.org/licenses/BSD-3-Clause) or the [MIT License] (http://opensource.org/licenses/MIT).

Subscribe for roles updates at [FB] (https://www.facebook.com/SoftAsap/)

Join Gitter channel at [Gitter] (https://gitter.im/softasap/)
