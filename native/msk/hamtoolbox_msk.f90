! C-Schnittstelle zu MSK144 aus WSJT-X (lib/, GPL-3.0) für HAM Operator Toolbox.
!
! msk_c_encode : Nachricht (≤ 37 Zeichen, nullterminiert) → Töne 0/1 (144 bzw. 40 bei Kurznachrichten),
!                Zahl der Töne und Nachricht wie empfangen. Rückgabe itype (< 0: ungültig).
! msk_c_block  : ein Analyseblock von 7168 Samples (int16, 12 kS/s) an den Echtzeitdecoder `mskrtd`;
!                aufrufen im Halbblockraster (3584 Samples). Liefert eine Zeile (UTC, dB, t, Hz, Text)
!                oder eine leere Zeile.

function msk_c_encode(cmsg,itone,nsym,csent) bind(C,name='msk_c_encode') result(itype)
  use iso_c_binding, only: c_char,c_int,c_null_char
  implicit none
  character(kind=c_char), intent(in)  :: cmsg(38)
  integer(c_int), intent(out)         :: itone(144)
  integer(c_int), intent(out)         :: nsym
  character(kind=c_char), intent(out) :: csent(38)
  integer(c_int) :: itype
  character(len=37) :: msg,sent
  integer :: i,it(144),ityp
  msg=' '
  do i=1,37
     if(cmsg(i).eq.c_null_char) exit
     msg(i:i)=cmsg(i)
  enddo
  it=0
  ityp=-1
  call genmsk_128_90(msg,0,sent,it,ityp)
  nsym=144
  if(it(41).eq.-40) nsym=40
  itone=it
  if(nsym.eq.40) itone(41:144)=0
  itype=ityp
  do i=1,37
     csent(i)=sent(i:i)
  enddo
  csent(38)=c_null_char
end function msk_c_encode

subroutine msk_c_block(id2,nutc0,tsec,ntol,nrxfreq,ndepth,cmycall,chiscall,cline) bind(C,name='msk_c_block')
  use iso_c_binding, only: c_char,c_int,c_float,c_int16_t,c_null_char
  implicit none
  integer(c_int16_t), intent(in) :: id2(7168)
  integer(c_int), value :: nutc0,ntol,nrxfreq,ndepth
  real(c_float), value :: tsec
  character(kind=c_char), intent(in) :: cmycall(13),chiscall(13)
  character(kind=c_char), intent(out) :: cline(81)
  character(len=12) :: mycall,hiscall
  character(len=80) :: line
  integer*2 :: d(7168)
  real*8 :: pcoeffs(5)
  logical*1 :: bshmsg,btrain,bswl
  integer :: i
  mycall=' '; hiscall=' '
  do i=1,12
     if(cmycall(i).eq.c_null_char) exit
     mycall(i:i)=cmycall(i)
  enddo
  do i=1,12
     if(chiscall(i).eq.c_null_char) exit
     hiscall(i:i)=chiscall(i)
  enddo
  d=id2
  pcoeffs=0.d0
  bshmsg=.true.
  btrain=.false.
  bswl=.false.
  line=' '
  line(1:1)=char(0)
  call mskrtd(d,nutc0,tsec,ntol,nrxfreq,ndepth,mycall,hiscall,bshmsg,btrain,pcoeffs,bswl,'.',line)
  do i=1,80
     cline(i)=line(i:i)
  enddo
  cline(81)=c_null_char
end subroutine msk_c_block
