# MPI transport settings for SciTech. Source after env/scitech/modules.sh in every MPI job.
#
# The default (pml ucx) routes inter-node traffic over the slow VLAN-10 path: ~297 us latency and
# ~23 MB/s (probe jobs 25483/25485). OpenMPI's ob1 + TCP restricted to 10.205.20.0/24 (julia bond0,
# haskell vmbr1) gives ~16 us and ~1.17 GB/s. Intra-node traffic uses shared memory (vader).
export OMPI_MCA_pml=ob1
export OMPI_MCA_btl=self,vader,tcp
export OMPI_MCA_btl_tcp_if_include=10.205.20.0/24
export OMPI_MCA_oob_tcp_if_include=10.205.20.0/24
