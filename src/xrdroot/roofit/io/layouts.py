"""ROOT 6.40.04 workspace layouts and relocatable streamer descriptions.

Harvested from a native workspace by ``tools/roofit_write_schema.py``.
No ROOT installation is needed to use these descriptions. Each member tuple
is its name, ROOT streamer type, C++ type and fixed array length.
"""

from __future__ import annotations

import base64
import json
import zlib
from functools import cache

#: Class versions and their persisted members, in declaration order.
LAYOUTS: dict[str, tuple[int, tuple[tuple[str, int, str, int], ...]]] = {'TNamed': (1,
            (('TObject', 66, 'BASE', 0),
             ('fName', 65, 'TString', 0),
             ('fTitle', 65, 'TString', 0))),
 'TObject': (1, (('fUniqueID', 13, 'unsigned int', 0), ('fBits', 15, 'unsigned int', 0))),
 'RooWorkspace': (8,
                  (('TNamed', 67, 'BASE', 0),
                   ('_uuid', 62, 'TUUID', 0),
                   ('_classes', 61, 'RooWorkspace::CodeRepo', 0),
                   ('_allOwnedNodes', 61, 'RooArgSet', 0),
                   ('_dataList', 61, 'RooLinkedList', 0),
                   ('_embeddedDataList', 61, 'RooLinkedList', 0),
                   ('_views', 61, 'RooLinkedList', 0),
                   ('_snapshots', 61, 'RooLinkedList', 0),
                   ('_genObjects', 61, 'RooLinkedList', 0),
                   ('_studyMods', 61, 'RooLinkedList', 0),
                   ('_namedSets', 500, 'map<string,RooArgSet>', 0),
                   ('_eocache', 61, 'RooExpensiveObjectCache', 0))),
 'pair<string,RooArgSet>': (1, (('first', 500, 'string', 0), ('second', 61, 'RooArgSet', 0))),
 'RooArgSet': (1, (('RooAbsCollection', 0, 'BASE', 0),)),
 'RooAbsCollection': (3,
                      (('TObject', 66, 'BASE', 0),
                       ('RooPrintable', 0, 'BASE', 0),
                       ('_list', 500, 'vector<RooAbsArg*>', 0),
                       ('_ownCont', 18, 'bool', 0),
                       ('_name', 65, 'TString', 0),
                       ('_allRRV', 18, 'bool', 0))),
 'RooPrintable': (1, ()),
 'TUUID': (1,
           (('fTimeLow', 13, 'unsigned int', 0),
            ('fTimeMid', 12, 'unsigned short', 0),
            ('fTimeHiAndVersion', 12, 'unsigned short', 0),
            ('fClockSeqHiAndReserved', 11, 'unsigned char', 0),
            ('fClockSeqLow', 11, 'unsigned char', 0),
            ('fNode', 31, 'unsigned char', 6))),
 'RooAddPdf': (5,
               (('RooAbsPdf', 0, 'BASE', 0),
                ('_refCoefNorm', 61, 'RooCollectionProxy<RooArgSet>', 0),
                ('_refCoefRangeName', 64, 'TNamed*', 0),
                ('_pdfList', 61, 'RooCollectionProxy<RooArgList>', 0),
                ('_coefList', 61, 'RooCollectionProxy<RooArgList>', 0),
                ('_haveLastCoef', 18, 'bool', 0),
                ('_allExtendable', 18, 'bool', 0),
                ('_recursive', 18, 'bool', 0))),
 'RooAbsPdf': (5,
               (('RooAbsReal', 0, 'BASE', 0),
                ('_rawValue', 8, 'double', 0),
                ('_errorCount', 3, 'int', 0),
                ('_traceCount', 3, 'int', 0),
                ('_negCount', 3, 'int', 0),
                ('_selectComp', 18, 'bool', 0),
                ('_normRange', 65, 'TString', 0))),
 'RooAbsReal': (3,
                (('RooAbsArg', 0, 'BASE', 0),
                 ('_plotMin', 8, 'double', 0),
                 ('_plotMax', 8, 'double', 0),
                 ('_plotBins', 3, 'int', 0),
                 ('_value', 8, 'double', 0),
                 ('_unit', 65, 'TString', 0),
                 ('_label', 65, 'TString', 0),
                 ('_forceNumInt', 18, 'bool', 0),
                 ('_specIntegratorConfig', 64, 'RooNumIntConfig*', 0))),
 'RooAbsArg': (9,
               (('TNamed', 67, 'BASE', 0),
                ('RooPrintable', 0, 'BASE', 0),
                ('_serverList', 62, 'RooSTLRefCountList<RooAbsArg>', 0),
                ('_clientList', 62, 'RooSTLRefCountList<RooAbsArg>', 0),
                ('_clientListShape', 62, 'RooSTLRefCountList<RooAbsArg>', 0),
                ('_clientListValue', 62, 'RooSTLRefCountList<RooAbsArg>', 0),
                ('_proxyList', 61, 'RooRefArray', 0),
                ('_boolAttrib', 500, 'set<string>', 0),
                ('_stringAttrib', 500, 'map<string,string>', 0),
                ('_valueDirty', 18, 'bool', 0),
                ('_shapeDirty', 18, 'bool', 0),
                ('_operMode', 3, 'RooAbsArg::OperMode', 0),
                ('_fast', 18, 'bool', 0))),
 'RooSTLRefCountList<RooAbsArg>': (3,
                                   (('_storage', 500, 'vector<RooAbsArg*>', 0),
                                    ('_refCount', 500, 'vector<unsigned int>', 0))),
 'RooGaussian': (1,
                 (('RooAbsPdf', 0, 'BASE', 0),
                  ('x', 61, 'RooTemplateProxy<RooAbsReal>', 0),
                  ('mean', 61, 'RooTemplateProxy<RooAbsReal>', 0),
                  ('sigma', 61, 'RooTemplateProxy<RooAbsReal>', 0))),
 'RooAbsRealLValue': (1, (('RooAbsReal', 0, 'BASE', 0), ('RooAbsLValue', 0, 'BASE', 0))),
 'RooAbsLValue': (1, ()),
 'RooChebychev': (2,
                  (('RooAbsPdf', 0, 'BASE', 0),
                   ('_x', 61, 'RooTemplateProxy<RooAbsReal>', 0),
                   ('_coefList', 61, 'RooCollectionProxy<RooArgList>', 0),
                   ('_refRangeName', 64, 'TNamed*', 0))),
 'RooRecursiveFraction': (1,
                          (('RooAbsReal', 0, 'BASE', 0),
                           ('_list', 61, 'RooCollectionProxy<RooArgList>', 0))),
 'RooConstVar': (2, (('RooAbsReal', 0, 'BASE', 0),)),
 'TProcessID': (1, (('TNamed', 67, 'BASE', 0),)),
 'RooNumIntConfig': (1,
                     (('TObject', 66, 'BASE', 0),
                      ('RooPrintable', 0, 'BASE', 0),
                      ('_epsAbs', 8, 'double', 0),
                      ('_epsRel', 8, 'double', 0),
                      ('_printEvalCounter', 18, 'bool', 0),
                      ('_method1D', 61, 'RooCategory', 0),
                      ('_method2D', 61, 'RooCategory', 0),
                      ('_methodND', 61, 'RooCategory', 0),
                      ('_method1DOpen', 61, 'RooCategory', 0),
                      ('_method2DOpen', 61, 'RooCategory', 0),
                      ('_methodNDOpen', 61, 'RooCategory', 0),
                      ('_configSets', 61, 'RooLinkedList', 0))),
 'RooCategory': (3,
                 (('RooAbsCategoryLValue', 0, 'BASE', 0),
                  ('_rangesPointerForIO', 500, 'map<string,vector<int> >*', 0))),
 'RooAbsCategoryLValue': (1, (('RooAbsCategory', 0, 'BASE', 0), ('RooAbsLValue', 0, 'BASE', 0))),
 'RooAbsCategory': (4,
                    (('RooAbsArg', 0, 'BASE', 0),
                     ('_currentIndex', 3, 'int', 0),
                     ('_stateNames', 500, 'map<string,int>', 0),
                     ('_insertionOrder', 500, 'vector<string>', 0))),
 'pair<string,vector<int> >': (1, (('first', 500, 'string', 0), ('second', 500, 'vector<int>', 0))),
 'RooLinkedList': (3,
                   (('TObject', 66, 'BASE', 0),
                    ('_hashThresh', 3, 'int', 0),
                    ('_size', 3, 'int', 0),
                    ('_name', 65, 'TString', 0))),
 'TString': (2, ()),
 'RooCollectionProxy<RooArgList>': (1,
                                    (('RooArgList', 0, 'BASE', 0),
                                     ('RooAbsProxy', 0, 'BASE', 0),
                                     ('_owner', 64, 'RooAbsArg*', 0),
                                     ('_defValueServer', 18, 'bool', 0),
                                     ('_defShapeServer', 18, 'bool', 0))),
 'RooArgList': (1, (('RooAbsCollection', 0, 'BASE', 0),)),
 'RooAbsProxy': (1, ()),
 'RooCollectionProxy<RooArgSet>': (1,
                                   (('RooArgSet', 0, 'BASE', 0),
                                    ('RooAbsProxy', 0, 'BASE', 0),
                                    ('_owner', 64, 'RooAbsArg*', 0),
                                    ('_defValueServer', 18, 'bool', 0),
                                    ('_defShapeServer', 18, 'bool', 0))),
 'RooUniformBinning': (1,
                       (('RooAbsBinning', 0, 'BASE', 0),
                        ('_xlo', 8, 'double', 0),
                        ('_xhi', 8, 'double', 0),
                        ('_nbins', 3, 'int', 0),
                        ('_binw', 8, 'double', 0))),
 'RooAbsBinning': (2, (('TNamed', 67, 'BASE', 0), ('RooPrintable', 0, 'BASE', 0))),
 'RooRealVarSharedProperties': (2,
                                (('RooSharedProperties', 0, 'BASE', 0),
                                 ('_altBinning', 500, 'unordered_map<string,RooAbsBinning*>', 0))),
 'pair<string,RooAbsBinning*>': (1,
                                 (('first', 500, 'string', 0),
                                  ('second', 64, 'RooAbsBinning*', 0))),
 'RooSharedProperties': (1, (('TObject', 66, 'BASE', 0), ('_uuid', 62, 'TUUID', 0))),
 'RooTemplateProxy<RooAbsReal>': (1, (('RooArgProxy', 0, 'BASE', 0),)),
 'RooArgProxy': (1,
                 (('TNamed', 67, 'BASE', 0),
                  ('RooAbsProxy', 0, 'BASE', 0),
                  ('_owner', 64, 'RooAbsArg*', 0),
                  ('_arg', 64, 'RooAbsArg*', 0),
                  ('_valueServer', 18, 'bool', 0),
                  ('_shapeServer', 18, 'bool', 0),
                  ('_isFund', 18, 'bool', 0),
                  ('_ownArg', 18, 'bool', 0))),
 'RooPolynomial': (1,
                   (('RooAbsPdf', 0, 'BASE', 0),
                    ('_x', 61, 'RooTemplateProxy<RooAbsReal>', 0),
                    ('_coefList', 61, 'RooCollectionProxy<RooArgList>', 0),
                    ('_lowestOrder', 3, 'int', 0))),
 'RooBinning': (3,
                (('RooAbsBinning', 0, 'BASE', 0),
                 ('_xlo', 8, 'double', 0),
                 ('_xhi', 8, 'double', 0),
                 ('_ownBoundLo', 18, 'bool', 0),
                 ('_ownBoundHi', 18, 'bool', 0),
                 ('_nbins', 3, 'int', 0),
                 ('_boundaries', 500, 'vector<double>', 0))),
 'RooRangeBinning': (1, (('RooAbsBinning', 0, 'BASE', 0), ('_range', 28, 'double', 2))),
 'RooDataSet': (2,
                (('RooAbsData', 0, 'BASE', 0),
                 ('RooDirItem', 0, 'BASE', 0),
                 ('_varsNoWgt', 61, 'RooArgSet', 0),
                 ('_wgtVar', 64, 'RooRealVar*', 0))),
 'RooAbsData': (7,
                (('TNamed', 67, 'BASE', 0),
                 ('RooPrintable', 0, 'BASE', 0),
                 ('storageType', 3, 'RooAbsData::StorageType', 0),
                 ('_vars', 61, 'RooArgSet', 0),
                 ('_dstore', 64, 'RooAbsDataStore*', 0),
                 ('_ownedComponents', 500, 'map<string,RooAbsData*>', 0),
                 ('_globalObservables', 64, 'RooArgSet*', 0))),
 'RooDirItem': (1, ()),
 'RooVectorDataStore': (7,
                        (('RooAbsDataStore', 0, 'BASE', 0),
                         ('_varsww', 61, 'RooArgSet', 0),
                         ('_wgtVar', 64, 'RooRealVar*', 0),
                         ('_realStoreList', 500, 'vector<RooVectorDataStore::RealVector*>', 0),
                         ('_realfStoreList', 500, 'vector<RooVectorDataStore::RealFullVector*>', 0),
                         ('_catStoreList', 500, 'vector<RooVectorDataStore::CatVector*>', 0),
                         ('_sumWeight', 8, 'double', 0),
                         ('_sumWeightCarry', 8, 'double', 0),
                         ('_currentWeightIndex', 17, 'ULong64_t', 0))),
 'RooAbsDataStore': (1,
                     (('TNamed', 67, 'BASE', 0),
                      ('RooPrintable', 0, 'BASE', 0),
                      ('_vars', 61, 'RooArgSet', 0),
                      ('_cachedVars', 61, 'RooArgSet', 0),
                      ('_doDirtyProp', 18, 'bool', 0))),
 'RooRealVar': (10,
                (('RooAbsRealLValue', 0, 'BASE', 0),
                 ('_error', 8, 'double', 0),
                 ('_asymErrLo', 8, 'double', 0),
                 ('_asymErrHi', 8, 'double', 0),
                 ('_binning', 64, 'RooAbsBinning*', 0))),
 'RooVectorDataStore::RealVector': (1,
                                    (('_vec', 500, 'vector<double>', 0),
                                     ('_nativeReal', 64, 'RooAbsReal*', 0),
                                     ('_real', 64, 'RooAbsReal*', 0),
                                     ('_tracker', 64, 'RooChangeTracker*', 0))),
 'RooChangeTracker': (1,
                      (('RooAbsReal', 0, 'BASE', 0),
                       ('_realSet', 61, 'RooCollectionProxy<RooArgList>', 0),
                       ('_catSet', 61, 'RooCollectionProxy<RooArgList>', 0),
                       ('_realRef', 500, 'vector<double>', 0),
                       ('_catRef', 500, 'vector<int>', 0),
                       ('_checkVal', 18, 'bool', 0))),
 'RooExpensiveObjectCache': (2,
                             (('TObject', 66, 'BASE', 0),
                              ('_nextUID', 3, 'int', 0),
                              ('_map',
                               500,
                               'map<TString,RooExpensiveObjectCache::ExpensiveObject*>',
                               0))),
 'pair<string,string>': (1, (('first', 500, 'string', 0), ('second', 500, 'string', 0))),
 'pair<string,int>': (1, (('first', 500, 'string', 0), ('second', 3, 'int', 0))),
 'RooExponential': (2,
                    (('RooAbsPdf', 0, 'BASE', 0),
                     ('x', 61, 'RooTemplateProxy<RooAbsReal>', 0),
                     ('c', 61, 'RooTemplateProxy<RooAbsReal>', 0),
                     ('_negateCoefficient', 18, 'bool', 0))),
 'RooRefArray': (1, ()),
 'RooWorkspace::CodeRepo': (2, ())}

#: Native streamer entries, compressed together; class references are relocated.
ENTRIES = (
    'c%1FMXOrqm(<S;>hJy(ZhX@G-g24*!J#rHRNO<qP`R%u=B)ov$ea<`gePV_Wy?4`?s;sKam6<EE{@4HdtDF@_t>#~U'
    '6Mz4e8u4!Wm|cYMqI2V4v*W2`5;d{#R#=NRJ3c6Eli($WGmg6)R$P9#9E8;xsL(=qoLXA^>qG@UOMur|1m&aBr()V#'
    '$0rTn%o)X7B~2T>4ZnZ5Z1ATJ$H^!Q-sU<NFhA*K3e)i+U6Sfe++ptND*b#kfa5j-Cm3hl6iU$cCSEMME+1uR<IH^8'
    '(n)!<yDd@GV6f1bQ5Y>!8j2lb*dE8NB?JEQAhymbZF4<7Nv89}pmdpx=|wKu3}xkfnV}Z^)o8)-6mP&?QOXW~jowQL'
    'euAdkD+=L3;Utf**vN<3$$3Vx0loPMU!jLTa<4;sc~~pSg&^vuA_Yg~_&6$~JSwNw1gBsOK8?ysnk^kk7<P|>(cknl'
    'hl4xI`2tb<F9(F<fBo;j!G_97{Z?an*-@4cJ4#Az;Epol&pWD;?1cH)%zwnAY$O|Lmi2v{56unnb>F-=+6zVpA2Rs1'
    'Owr;l;y7KF@WY`(J`D{0gi<O$k6<swXPlR!F_G?AGhj!Vv-rNLF|dXnTn%D11luZf6P1hgEi@XjIkf1~zMOl2hDM8;'
    'aSlG0<-9SYUlLLk8#`sdNC~zY#&I$CG$56S)Dt>f-zl{G6&vTvT9;tojk+oapvzRp8b8}i9_u)52qmD@yg1$%m~b*<'
    'emqdIOuC#OXdK>{AE$+283${yj!Hb2OG|igBZ+!zxQ7!{d-PX>B>ZTZi<1dEnGY6IvC;bLZzo)9!M1$6*49GWu7jht'
    '->-EsVY40P#J=QQ&^5`q8lKo@VRDMr;=MeMd(CcZdSwM0Xhc?-`6S*Ib-H8#e35kp-}^jto7<cXAx+U=<j57+C$*BO'
    'kE{>ul&2dK)hL4xB@;YhGgyp*Rks6M)*911uC=4+40%iJ*q?QCgF~Ut6w_e}h;f*t`4Jz3D`LE86tgpQ?zduWH*jpA'
    'lM{|Q%I$QYaT=e6nDu6s$y~6qyMMAVpA>ZFHF$Bbq{l<1HV>zIl*HJ<1{A7RE31pj(d0(cDvwHL511!Os4KvcW+-Wf'
    'EKzLudLBvR+?EAwy2yyMD~-`CakR<v#fc#Mb=7fu(dnzX)3vT<xNV$gkq2>(XY%ocqne6V8(0r}14E-KP1%<HepJ3X'
    '%bP7c%}%??JUfk#BS2QUbfZSv3bbGqaCTfRY1n9)Jp*BPlFXsuw?xczFv$7zLWn7rYgQnQQGlJYRjUxqRoTi&i&@~_'
    '4ofbQ+vARIVUGu$mE_l18IuB*-PJ`srp+?>zBiiKZ_EdFggaM)E}6FvvenGy?Nl47`WBoT5-*{tCZ~;#=5DG)pAmV>'
    '+3$sCWh|Inl9k@Br(U4&yJ=c<wpe!TtJ&EM=65lL-So^Hnn{O%MMIP%W<+Hk;T75aI*$@~Tc)<>;#wB!dQ<-8<e9^3'
    'Wc1))3E2_=&5?p<F!y8$Yy_DcNIc_NNG^NS%lS-fNigMuu?D+8+i5;fwS$!*Nb#_aRlua1d*QtE7QYOU5G<mgA9yu<'
    'w{Gjf4+Wdw?yWzmw|sZ&=rM=-4vdOCuaF|{a%7VOo7Gr*Je={$il(&keo00>Z6-@`bEzES?O@;op2g1A9MV&4CO0-q'
    'RHvDt#d+QZ7Jx{yoz=+3%pKGgtU~o9aQ#4pts3h?W&6~t-)4m4EgEc}qE=}4v1)GE9=V}(lb>X7tShn)?j!Km#ETVn'
    '4ls6lh)2-p0oCHk2$99%z-#@1EcinVe1J6!u#4^ZeSCPh(6O~!00QhzY|6G<NfpdY_bT{&_I6W?MVlRfADc0QHg$~4'
    'NVEG*?V=_^tJQUJBRigU>UBqxvY%u6C|to4JeQf<OW>RK@QpthE>33av<A$a+pyz6yCb<As}>&N2V+%Dm?K6s9@H3$'
    'P?9Iv{@H16{9yn1G?!c*=khzmY}$9-&rSfkD1!6abCmMe>!JJo>a!nDo>N}^U~hrO%sijG65}~Y8mrz1v_)0f0zyNI'
    'f%6geH%^wlp2;7>K3edRAxYz1#QwQ-qZ@AjC|zTb^5+)d<zh>=jccyzQo%uVW$nmYz(;BNP_TZc;ID*O>~to;r=+cL'
    '>y<@4TinZnomVP8+&bKThmpEIQwWrMk{EZUxbWzJ3p!Sq7fgA322BG^8j7>|QP@#g*r9BYhr%vBAGM7pyklwy@0RV*'
    'xWv?V;(@ISyCgfaM_mx)WPy&TTG7$C>AI*`phjONU~LZug3c6hgB><@G)SqrLZ6ae>e@xN8Ap(5D)#1{#d6*ocm4+O'
    'iJo^#t)=e*l+DNYKv{6>9WRar08dl`-yX!BNzfw%9!Z%6XWCku0W&*u<!sA6%fMGc_-}Tox?`otI`ry}$=?CpF|qli'
    't_y}{BOx!8(;Gbk@a;i*&5YyamJxR*qyzkwdU1hzEekN#`voxIYX?Bf>o|DY?)$noE)sSm{Xyi~;CQH(2S4g0)QN=;'
    '=EO!>kvS<?%^ENn!dia9dJ@(45JF35=N?9d4%p8|bzW^Zip0l(3ow>f_Oh_pdsK{P{T76Zt<N6N{pZ$JuFND?1Anmr'
    'x6IKCqbb9QIz_{9nnqfDZk<g|_ps~oQDBf69UiqEmyd^j!W2{I4Lmj>dFd`Xs`a#V_LN`Jr-@|1E|`vK8*?~I4uKO='
    'I^K=1{YYlWYN6xLEC!Yt7b*nF+bL3&oJ-nnnsI+kx_|Nph>MA<Fr`IkG8_VzvNsw3^|uYlH1OinU1dr*x6THfhwDkE'
    's`IG0j2LsA&{HG>!nW4yU)&AeUr=*5h-zTrK(d#r^De9IZrB(asZ_8qVH0>yx$(FKDRdyA2CK?`o`+aV`A(!cl`T~E'
    'oM+Mr+xaDIadV7S<p&*#$ZRuxx8_b|&7GAjl$H2wm!Maccki>9#IuVU+Zl9r5|4G905f~MNNI|}>N=+U^+9Q>E;k;w'
    'yR-$&_h7ZY4fkr792F!)ph(?k2rOHVLbO*_9_b_%GR}b{_N?KXe<rz{Wd>N#&;WqP9aJ{%9|ScL4YC0Y0yaJtA<FJc'
    'wxwkq9^;mze4-rMeFu->Q{9Vn(;<H`q?M{@TQuVV0>C}e#UNmniQ;ARqhr)-usefM=(Gkl-fTYNlHktg*vxKa<-Eco'
    '#Uwb+3XyG-8;o$5U=BGe03FmzG>?@-U_B}ci5N?Muobh3S1qo(3~>R=HGoWQp6s(`2mh-IZTkV(T<h_SG-uxK6`(Ra'
    'm!2h#kU%RQo{DQM6Bfe564W$#{SQS<p`#1*`KSXVR209(Jgm#064F93560hlm~SS|6gs+Pp;>C5c*`k80jFvm7CN0e'
    '#}tD#ve2mY0glEOKuj=z`1L_Di%`s_gtUMb$^)yt6s2M7qScM(_gdZQ_Bvl;9bmN2r>Ys(^+twB-6<acGGlJODjyh1'
    'cvU`^ha7UNR1)FKz^c@H)fg3qF&M%<J>dvqH|dbsL4O>~XDKf{CeYHb_JxY2F#>Hj6JIRNLUhQMMpf%PoD0FKTL976'
    'mI-t&0KTHf_n+sF<v3qhoC;=_YZ-0oEG6J@Y|3DdWf<OF>PN)2F&v=zojr&Y4jB!xVIr3mzs0hM5{^k!HRqHaz)m|T'
    ';1Q}c_&i)rjKJ8itrbSY4M!bpM`gG(&KvesId4qoVLOYR0XUwe3{Z`YgN%lWtQ#2G#N8o!_vj980XK=lI!WZjO|@ma'
    '@5RVegW9HbT&zKzUX<Z)cyJoPeKUTx<C8Kz7s8{=Fm3H7)9h660DmS_&vD+Ki;S9%-T<5jaE&^37hN)qyfjx3Q)z!_'
    'r4tRSLkf7zg8l!e$xNOmL&d7Ko?ya9J9e7SOyP{;?6fBV?A?e*xS`<k)8$iT$h(VX9BmZ|cb;Z37f)7z?=qGyFOC6V'
    'h;u>wXKEoVX`R^&mzw9iKnGI+aUY#IJ0f)+e3}e&RZ$F}QH#T0)6drSr1A2X$?*F|W;=;Aa;yhq4k1T?7spPkBKC+O'
    '_%l7<>fgi;9G$!u$~68p5Y7jY+AmeN8xJ@yasEl|vtEC8%C^iKR%jpXM_`PY2(wH$<b&us_;L(_MKU&mheZD0(}R#4'
    '=IcQWaD!oWcZGY+X1>|}>u)<!W+(o=GSe=5-52Z(l$ng338`miGkSBg6|Rpr;4e`O$A`6mibliYm4tcyqS4$Vr-Gfs'
    'w$(cv6;^Q6d{=^FX+OK1@>r6A1e-C&r_5rsOfdNYPv(tAeZ9fPBS~5~(?ua1PS={Hd^HMA<hCSf3x%R+(BvM%#djM<'
    'Yd+BHMB?GekU4dp#fQpNFK&XmXJnsy(L#?SMrI0z={Y<ubf~iK?A_^gdeF|t^$~a6P)g!JV*n&muNZA$9<;4N67B=r'
    'S=(WFEtVG7CU1<L1P5lOj&*%7$(4nWF(K-s;OO7GR>V)dK9^_%n0TEwE+CRS2v~&k3Fh>`eHUh^%<FETg^06iw1^$~'
    '-2ehKV@QqnD)^2EhJ8ImYP?Vh?eG01!aZKG6S~j_KP(-g?ds2<)Dnf(u{i)!2%f=Itt9+|Luj?QfRYoy$~HF8(3v=I'
    'Ax44opveL;>0<13&e%C0<F&|p2*-2I?{lWE$%h&AyELCdrIiL+L1|hTM#1ohy~h=FR@S)zh5|}dBqC|$m>n2yPz+8N'
    'E`T}lQ@S2co|NdKef5JysX*B?ckWYT#rPWgxX@Li(YSRhFUo6>={|%PCgx3)RaM~J#MXOIYbBTjsCm%n9ld^Xe;xgu'
    'ux}BXsYo2Yjoy~B%>~`0vF0rq*BPvg&mbDo@ph7}xpL6cPQWlBI@6wSYSPXck?aT6;T#Oy){Q*MK3rLeUN1YW^v4nt'
    'JuO*piVrdQ+U_W{j7=|7tR!t*C||YGg1#M+iW1+>ET-GNU`q7;;EOzFusnps6ceK)R0Y67=dly#OWCt9Ck4(zbOF?Z'
    '*OwNsp?Ucm_;26(zCi9sjGsVhq~$eo_Lql;@95?r<nA<fn_h;^Wb0bCXYl$}XUR{UcAC{U>-YQb0?pZ(y%+}Xi0XMu'
    'V$%H8WQLY6lL_nT0kVL~WL!+(;X9ZVFx@%_ggM1`^N4~Izp~5wzEi13M16?Og12pKFslRoO|JtOH7vq=D){zK=OOv-'
    '0v>l3uqM2>fW_9J_rU@ptD`s1ELO^I!ez4{RI6&3-hJRAyB7<n?NAD)kMYBI7Lb%JAiZ{=Tt54ZZ3-vT7LFwaM$gsZ'
    '{}!T7+ahRDAW2@IGnaVxu?T*(#L}F{+cE*SXctozRH2$Zd#YvjO%fFu;zB3&8O{Tjw!8(?8n}@iptw>icW(!9V#E|z'
    'x-A%0-U6R-UVnUfSjqXa#>}x91Jv_j@nuT}>(w%pA1-f62cOzMr7?gZF-OJyK#u`+;5tj1(-a5Zb{;?m>jWJAX@CWW'
    '$$0=?^wQ3S3WW?U#+j_pX?Re6-1f8lKAlxOp_+g3#c@0D4nPn#U0P0m=7QY*UUZ4@3@mNal3r(Ada0-zI)re>aYWHU'
    '@SzyNPTS`UJMntlLc4_9fQ!@@<v0?IbK!?W(e@KR4zJWl$c-3xTt(AIHzK8^1WavcaE$ZU%;$K=#cb0J5b-8@FXEHl'
    '0grwVxNwK0VDyJ{oR93ffa$4(|4p&SmR9p;vA2WR5?cJCgv6e622TD*u}|5FzJ@_tqZREA6D~w_Vw|0vr%8$GL~$i#'
    '+aDq$R1>h#@hk_n>}h_T*lCi$q?jstA)?Kh;YT81`2%+dCwN01<Bge<wdo#&8V^gc_sX;&I0Xh9jp{($d8h0{W4lT3'
    'F~`^k`+4hU3cJ0<5f@v=M?_pie}FIjJuyjEt;Lo&yhM?YllQuHm0N7#j<G%SRUY)&^x)8Ew`eDU7auHYITm8<;{vai'
    'poj=(FvpVS-%{R~NR6wZM25`xaO<+|do_I?vVx9rj{$(0_U?7-cV(JjYhmYl>Uk59J^4Mr+YPinZ%w9?Zo=_pDAjev'
    'ef2)?E(vbVmt1Y&fgvT$Aya0tvpphUMw+{>>+iH|v-K@-*r-JnhMp?Y%qPTPu9?Ys4%r>}k=qK<+_ngl#c??BA`qwh'
    'jD%<%4ct!j<J$<=r=hgRB4?D6{OWR-T(ZlZv$wz?iFW6Sdj@d41z<tPb}gPX1@BFxqJhKEhFuQ3|FQP$?igY6QF~gI'
    'xP>o~R<rGpyRZj#vXGSXoSoIw0o}k102bN^!0fs#{A&VnNpAU!e@T)LTt~mcz}!hR{5AEQe%u>)unE1i2N<4s79}tg'
    '*5lcbX^_@L6fJVfxA*C(-E#0%!x-A6oCS@prDMApTzB6pzo!7=OT2S!YBG7zq;omDO*fDlA7<u`%K6_OB=A;RyN}Bq'
    'QpgJRDg%YsdkItFGrg!gtY?zuxWlAUbZ~&b0ysRyLSVjDAFuT{qQL8SxuESNfz4UD0Bn}dz)og^X!Y#|O(5|CHPs$X'
    'eOEBm*Cjj^VG=*^@Fz|C9vFCg*?{C+9+iyFyDze4J$sSv_xtc2c2TEugdw=numQclm{0I1iEgDiU)Dx(X;QKSJ9&x$'
    'Un^?k(rntHWIB7@6jR3r7RF=cNPrbu1xQoN-nKUku<L%Zy$LPZ6!dz@mz~-d1^J7@#d|-1o_GHG+l9E5RPa5wa&5s='
    'AN>HEs4sKlJZ0)M;9opA?oF!2_TA2N&A~h`j?8EMr;#v)C7uoy>8i!R%$6mega@e<P#DG(im0&BGDgVU+EOo=L-Bqf'
    'ba#sFj;Cv!3Ta+wl{i&3WIZ@Fet7a034>`2(mj1^U&Tcw9t1DjB+-^h6r+yKJuWHe1wnsm0e`$xIPjL_c7wJX>#xSP'
    'asWt%e)3<np*vcU`hzSf37@yawF^e|u+NE5I2+-TrK3n35uk|T=*e>csE^Bn1KwImE;~R17XnlYxD-bh1h~;Vl1o)T'
    '(g5>QvVGaFHu^Xd47qs(#>7GbRy~waghmdb$lHt=+y0#?Fo&SW0}%4a_&5cUw``hc7!Qj7S5CokdP6L^P9b4Epvr)?'
    'JOyBRsD~+x3-?o?%2lRNH8PSbb^xm|wWnC@G$l|V3mk)Sktr4zNp@QBP~gR93h0@nQ>42QJLd!F_o721!0qFLCt0~x'
    '9IO0)z|0$72m*#bpSdL#h2&-W|MbjBuJMUX)QupZR`#uMKU9j%7jj&lq#FD9=_t9#dgQue<1o&cXQwU8K;{}k#q(v%'
    '-~>1YEZf(!o^Er=6uqvZN)YD4kFeDWh#vvG1rc~zM6dfev|wdvtowMQ7y%}3a;m4xHRB2xkrocbIZJS!GjMa!_<l~='
    '<J;_XM$Qy?(ahK76tJT|ZmE!su1pSvea~szIh#t<I$T-LN>NA)=t`n6EHFLiV2h9x%}?1h_#f^9@S+>|BRU80CAo&='
    'ayIfpo9eOmV}_nO8grtVvVQh;2GdjnST(Y`P=y!34PP*YuH%$G)i&D3QEx8*Z+lO{Egu06Pu3-4;g+9sgMHu4FtuY$'
    'D`~u)Fq|(9Fdw;;v~xNSe)T6W=(!j}+)vIcI6Q37H;w)RKm8kXn{tDp$NR6%Z3#U3stNz+b9+rRJkRZkwEx0y#)-a2'
    '59~U@<Pvdtf;BSQ14qN*5Q9};j>#Vh56l=O5HTCR3F(~gF&>~z<8GblqGZHsz901&az1G^R%Nq3JBMVHLpnz|@2#{<'
    'uX!duB{TqtS3Py$t@bJam+0*@Khe9{X|I|^!=;7BKF1~3Q3F$Gl^Jl3!e@wD%8hMTi$Vi`8130f7lc|Wr;Dw2XtEkF'
    ')4j#ga|NxwON7PZ{80U69iVJ@<_Wc;#9zVCl*}j}CuyDe8dRpMJAz@fS*!{pYP$q)aRF3FM;H}2tGBt$Z1iP6A=(0j'
    'v!SiPz0s&r2<fT9x><+RJ45CryEZF@M4fhu@=iomFnPQ`amk2d(+J$TW%S<qR6K_35@^+Z-Bdk}HZwRTyW_0{NG*DO'
    'l^WcnGQsvI@iNDlAWxFui|y|?4ltjI3@!Q&G8(!peN0>}7Cmu%VI6t#_Y1A%2p3#v@;Q{Y$Om?rx@`aeL>2rY+H~22'
    '>F`c~wSLBsTbF9S)cPfSS(REp`Bx~pmuv|<QgSE=thNMSVp9U{GgkYUbadQeqM@0P(4dgDoSo|%0v1Vdnlb`5-8p#6'
    'HbGt7!Hp;er-ss7x$;)~;u)e4Oqm~LqIdx#HX?~h(*n=Dt<QL>`XVvIJa)gQ!$lGPgA(iC3!uQ1o%>y&NKdN<-fR(%'
    'dH249H;%-aN0CGTl5(RIK6SPmqs*RvJE}@Q9|ADQ7ADcCfab0z??=@N_n5-kE?tUOHa{3z37&AUe|@|iYTw0Of>sH*'
    '^3b<5MLrhX_>@r4lySXq-Jp!L0nQ_YU4r;;5A7w+oMyz~s`V$8u&$>ga^)<eZ|D?t7-j;yIlABU+EqcO4YJ9~;FUIL'
    'rc`Nzi$%hU)~}-#oWnPqWq)3#+Xj7FAU(o6e?q#7A|6UBrqDd}ZmbsgQT535G%87&pp$NpR?)@eCGtJoy~fY)9(Sh$'
    '4x`ym+N3ul9YoPfE_|hD;2XM(G$|lxW*>0AmU65CyaHhO;FYt^>JPHe-b;<s!*h4uI&rt&k8AzM?9fXkEL`h|vdnQ^'
    'NBR1H#0~}H3w2x4uF-9+|N7f1t83c_b-hc5-j8q9B`ZxL*2ksliZ?VdFB_51+m?=YU&rSmRjKnRO#KflbzPUmW#+7T'
    '=Nm(SA7>5+i#uJ96nM@Tu*QY<ag<~VofW0TBL@U826x(=oN!co1oLSlZ#SjV_fOvPBEuPmhbCqAJ-NkI9iteuLAEo*'
    'E*O8XGgJs_R^jJGs|210zTng-M07<$;!QcrjR&Qi!Zr<bG1+N<@?U3hge5EPSrOKfVA<zH!!ke^Sns;Jk%fcC7k3oC'
    '@`4CQ5sVMt-ReQ^Z3-*Q<ytvtQ(&~FtY%a4Zr*MHo?XiiMW<0Z7bwL<jwcmP=1U<H>nqx)Tykk?3gP~?^(&fH#&bC#'
    '#a3fAU-Z_k=v-7PO%$#DYHV&=dv!$B6XB<m;^;>_7%-%jtxPBx>~|fd+$1{7m0U|h<NsFGeGeg?l7|kLolHHJvo`?l'
    'XOP47bK0P`QmuWW4LUZG%Q0zORpVs5STf@Lq8YLAhia{iuz3q)!FPJJ5*G(pEhoBy%WAtpq64=Y(JT84khKrpDnM4A'
    'I>b1I_dqtNF`y88O$nYZwTnkG6Quyz=6K0#hgkoj8Qp1!B7$-zY3!>7nPSM{VdmI$_C}i4W2Qi9HIGl;TBBSFB+B{u'
    'q|pK!^jd|0t>23==Q<fwQ|ra3n-fepLr7#>PlQjINFE6V%A=}Uz8K$W&abI;naK@yuHCwN8~Sgg>Y5m=gUQKcma2ZL'
    'eaOo3C)DgAJmo1r&2J4>nCFSWq)>zwPIJgzu8~SZ7vbE6FAhS|f0?(WY_MpXc}-W~*7+uo)x8xcakJUk)hIDug6-Mv'
    'brh)zWcPg%h_@wYP^!)+sgl)kNe9zglF(_VbwV4T)^RE;IuKhMx?1k6VPf&T>`=X=QQ4uP>kfTMNZocQ9o&cESaeF('
    'o!m4Z%XJ)zWjYkPC|X0aXFOiCrCnxOJ%EQwqaGX|6uc+X({neS11F>JSvS4u8$@9%%h5+M5``fEVyyxfdobLXLaL7@'
    '_Z1&I6*w<buNWY2=2X7>t5RiVd7-!89?cRjejYBYffPR$4|o)RhD%ba4Fnj0+)1`&c5e6V&TYYT92F5~2@FlDD->ke'
    'EdIncI@qjXMu08sNkE#e_&K&#iJxpf7-F}{{FJ^FX+5-L@^WH`sG4~Vw^#soQz9CqV1lekZ4JzFgyK)XqJG!|hi?Q{'
    'vw5XdlAtt2l(If-!dX$Ko-sVL<Bf};7Nz#$dUEEISzV~ePK+0Fmn7db1}j^gv=G#%FPy4g8hRErIT`@ok(Be%_^(J*'
    'qkb6IzqOaGPE>+H!L)#colcNe<74cn%TDJrij9Zb_JS#Am?PrAEuk&PFvDZBT`)P$Fu#4Arv0J#PR`gDI%mD&6PM=S'
    'TaZAmrLE0CcQ_zmGujMO@A^-a^=2CxL;!!i3Aq>769QcwnFBW>#e6zYh_?_^Tf&2}%mbsq6q1DC)FG!|%cFAWGC}cH'
    'w6BBFqt-XM$F~5Vjt^6IlB$!9BS2^W(gLJXeg20FQ2%!q;E&p?JXd{$uM3b%AHs%|Ab2I`PgX&6CS&j{gxSn4SB;we'
    'p|e7=&>9iV4Z=6q4`zhRP->~C+FVLw&cXA${n+zCkhNokA1t7D+`YI8#iJIDG!{-)7wqIHIAyY=m>rj{Ob`l^3^VfL'
    'MavyKOp%w_$zeeXEo0I0Z*Q}Cxi+c4-Dds5(JFzV8zyq4iq$+j-fuH8KfG=;vq<-=($DtVsRUmfWhZBwn~jzhS-D(g'
    'lD7GH_ij8#9v?v@L*Ew)Whe0g+z}4Zm<#k&a!mI=an#t<!_^Ys=wg`fZ>Eo&x68~VF*hyU^8K#_96F~EM=&bQW<yCE'
    'n-hx1+hpX|3Epi2Y-P!Q*?+(5m_l+_PeEL^I+OYClG|{<XXM}mL7#f>DO|TV9*WKwP1!TbL0n?GK$k}x7EbdY+uOC@'
    '<FIha0!!pfE?MkU+JrrbeIHlq+db@3-km2+rUi3(sXH?1B}a!rPvOk@GEIMDs)-iAh0m;8&E$YfkLTl&>_U;H*Zv}+'
    '2aeey^NHeI@2GUUdpOvRWXfO`+O7e42_3Ze0yYt)l(iB~AR~<E<>2h6!V+b#9&cR%m||jhmYJQ?4lgkagCQ%lkMpub'
    'VYnUEB-Wv7_C@1T+<M70{{%ecA2ZDYM2A*!XR?o_%FG-Oceq9;60)v(KzZEvw@`N0Q@r>k3v?HGFxYZ$BM+#@#nmbt'
    'm1ts$uPUp7A`c~Ts1kW_evUkJ?V9-LP2@r0AY6Jh1Qw6BC34B$1tdjlWJi`;_yL?_R}EGQQa>sLDU?hv5xiTB4(|0Z'
    'y_Mcj)u7`Hx0aG2cuYXzO7n}mKx~^#7OpOI{;SW76GFEZ%RWA*>f+rk{a=5RXwm(N_ltgN6pAmsb)bhg%_Oyti|(kU'
    'in<8;V(<>1dMj4{%%IYWHH4P`zc(*kPj^52CE()?N4fh7qTFid$;qP$l_YJimj*6z6Js-b+?HPZMK>y$U~0#f2dQUZ'
    'YnCaA*Gt1+)OBR2g{Yofb`0gL#p2M<Vu+aVOxIb@iYJLTC1&7l22ajYKWily<%TWnd^mhAjyi<^Y*GRU>|81_bH~IM'
    'F}u7+z8hFX!Q9B)(>qYHoutkCU<mo_g4Kj+pr4j?F_g}x3#RFG#dh0gSStPVq%nDDXsb!FG1Ehy2Sgv%IeH%cfcOlP'
    '-lnn*eZrmu(y(OF8g+L}<AIm4kYEiv7nLK*eeS#v^`_#QoyK=5l*8f0aXCVZbx6qF;0{r5*OAJS874`&mdCJQz=<6t'
    'oIpaf8Da#0@&rG{#(?CR0w*3NSG<S11jZrAEz+W9nTF@ci-;4jED)B{EXwT2mF<gkS87HKEAQ~<8UI04D`)&KVnPNH'
    '&2q2kg8R;3>sDhqnR|NUrSE@Sn}b>2H}$~9YAf~<7y#SV895T?yXIiI)ii_h`)HNu3T8-Ebna>jmrXI9<<%$@BxcyY'
    'QgW^o3V<-0FT1?XOz%p6BDG2td_~fMHhoSzEWrA`myR-Qz>p70xf3^1cta>~A=}=cJRFMIwb#3NqmJeA#)%?-PVxA0'
    'bFiPcEVFGwPVY_P*Hyo3E0gYx2dyR~&s<QY=R>!!UDT(0$%jA#@B&)-jG$|9JT9|i5~53OX{*|xqx!P6NXH>|%uAN*'
    'W<kA*1$7Y6z8K@rF{x_<XZxU2ZE;?ER-11x>z8td`nHc#w$*Eh&+a1jdTakNaQZ~&Ui81!{G4+sr6vT$$0ca09~(pt'
    'hR1r5t`)QrWdO?FKPaaFP~6e5LrM7J0g@E>HRs}-mTKb9t7{sm`i%P+*fT4EJw=GmfjwexDCwJ}jd7`%susbakwUj9'
    'e94TU&gr2aP|+?8rfq}Br^Zi99|{p<qIeSmoOM#Q@e{J%j@m^3GqPyLarutAoG&OLU3ba37;7K0<;9*Y_1q&I);8Rg'
    '_u(Y#v>umvG;(#`5Ux$DI8m3!Eg5uaG?$-GwmXm9%MTvUt0wln??{6CDG_xf$v!jMewdR=nyj`BT6&nGR|jpzfnEi)'
    '$xYjJ|E$=-Ip=QaT6%{EEx=S({IsCgr{o3<93DJeIBUJsw_*oUXcUr}mj2<%r^Bq;?OYx%Z#PwJs3(m&hC^W$fHCD{'
    'b2Va_UqN~j(Q_`{IAHj`ym-@>4kx6j*aM&Zevr0W{tY93U_kK}aluxcxKkXXZ1qf5JJz6(epskv3^s6!fmNW&3I`mu'
    'nECR!Wb@=6bcs_Mvfpzb70X^ppSzg)OGXH;OYPuUu|92iE@|kFMl_tQsLd+=3;JzPW5|7m;)O~`uZ7K5{b(6o#k8yP'
    '2=iL(g!WEgdBj|<PeBs;eg6dc#9lLzs}Gq-JfMGH<f}9VVGb?(^ejj7VPGPlo{5~UP9HLn<azmaqf6EKJc@21Q12=Z'
    '%fyf~b*Di>OWl1p&b~MLhlkS^>?wUO?;f{(@3P&uqkzirN^LrQP}W)#^*-zc8&aTy3Cp0Ar~*uZ{rejGzOSw?`+mIM'
    'z><ASLH^czXu8|$TUFQ}1!;+lcAx^X48of8mS4_PzhYPL^WfBe2eM8|XASETB~uHky`|(Hu@gO}l-3;2?yKj$y;P6t'
    '-(gm(>(W~G?(uZ>N#+9+q0q@GluLxPlFi8@(sEuXwf=fz9}D{K_$I-sk8RX!=F+vVXy?r!fx5|B`KMNMPlF`iBniwb'
    '!L)S6*(qbl$qnTpM#wg^z7=@uF7<@@E9+R8mT&R+13nRb$4n1b!p(n8E1m{07K{B}E22)H{@fS9?9>`ziM4SlFQd&#'
    'Rvx}%kY_VHW`HU{3Z~rIuSn?k?KCUnUVAbh1$*N$!hs5jT>t*4nu}A|!_G)QGh|1JfdO84p@9t~cEG<j+X2ozMKkTl'
    '33}S_Y^Ik{wX>Pub;qwgldoqpme3mBRl8>8vkBZw)N6S9Y+|8D1{EHu42T+-ZhIdVzglP>OCBWWp_PNFnds$p&J?Us'
    '4zK~ePJ3;druvY^_KxN0xjS+Jy3hvT^yo*ZFq5GI71CHBS^D_wgYZq>4OE!Epn#R1AeLlWz^Z*0JFq3||H=qVoVFcI'
    '{dNRF-!$@Z1XE=Mwv{>ce7_Zrx*TK{V0lhRiT=3qhj7N1=;Q0(s(h?7xfx&Dy{Uk)sQ6q<qs9dNN&XiyP@2!nmi&6)'
    'WXH==d4J%Vth4zx*l@qK?FX-~yP3hW<^Udju#2e$8)Ei4KYt%b`hS(>|HYN%#Et1H4jFM?>WcGL6M&{^YrgEY7MCsI'
    'ejy&-w#0}q3vdOJ&ymI^)$yUik)qCQZ2>z`^RuZ|K`+t+M}qSf$_6QG)1ril6>d956+$-y4e7&O1nP_*S=xham4&cU'
    'J4Vtj9<&+Ted`B%rXv{gr6o`ShNWmoRl}meU=2#vW-)N}8bdED0Bf+pJ1A5J2;;^@;8SiByd~4DffpA6EM)xZX$<(-'
    'cS9xn({oSsueF<}T#ubYIyo^@T;efL1ahHG4W(SEHZeS>%nM!H@M1TZfEWs5NwD236#T<cGz5zw&QIH8N~W`YwhJwt'
    '4_Dqn6CNeJ3j3*leTb6Q87u-EVDz&YM{F-TB602AtrPdQPD1=f#1vGEa6hOb%=afu>(ukk!=@?X`2vimp%94(58&43'
    'h^~+e^`&6r#o2Hf)SQi5j{PMo2eTNLfHRDn*`$zM9iAq1K(5w(0BuC)xrRTW|Iw)<8rG#qrm%@>uf^;Iluh`)2;i~l'
    '8n02WJo=GR>+Guve{C5G4YIfpGuWTphw;5!U3pwnk+%i7V!l_6qg;Fvc)#vKQ9ySWhMx1>u&fs5tYE}@z7#Mn7Y3s('
    'hVYaS2-dAUS3|1}!-Bcj)y`2LSNp#yv-NG6VA|R}wBe{sO5n%sg=*FqQR#wI<Gf+RRA`r6soT8`zr7sJy}2xIxiy*&'
    '#bxW}h07&y*VB!8->-7M7Coh&`(i^k{ClNhvT8W$Bja{^Df1eV3nKi=YcOq9c@5}X%8aW+effqn9OY1&h~G(5hfL0U'
    'Ox9jP0tr-=GrCW9!y@Z_Ocd@K?!hSD4~WAtS9KhHzZ;6hyI|Ktbms7S8QHa^T{j?=-bZJwwOK}v&e+TD0L7K0EZlY2'
    'r9$iR2(=a+l_MmhkAGN)o3!U+S-j82_@NK>&-VbdzAd6|SWJRz9MD};mn%yxECP6uXorM%nf40s6I6KjIDWmHR$Zj<'
    'fW5Zyy3t#7X|xTL>M24qR@(-!7|jT`fvB<#8aH_HcHQx?t@PYe|7nn~UE5SksGeHRKVSI=oSM8}X!+grl|Ge)oPr9x'
    '@-M0MmxB=+-`Fgse%#Rtr4W?p6P8lDdsW>qZIZ|^F`ab(06u2Yf0Qm+S#D04(-3Q#Zp<#`(98r8W8>Oor43(<jMY!*'
    '<kwb?s081n)^YneQW7$?(cX0`gu0N%^ssj&rA^z&71=h(#+J`cqE3@&@YZve;m+a!L;B0|>tOeE6n~fR{k!G|e$xoU'
    '*wlP!gfYsPVsaG(qA&NEpy}QvDJEz4As#O2WwCQS2Yd0jZuhCcDwraA9i(Dr;4Jgk%OX)N<1dKs>cq19-gLOKpWn0@'
    'wlYG@m|3`|Ynru1FiDK}ve%Qx!qK|`A~|Q6!X`o8TIu~l&VNomdhYjU@OB&QZfD|xI&lKF^0F!Sm<4*HC*SdNz1{~g'
    'jsI|vRsMQu&1AS6Pewi1@l-Yso|j<6%?fMWEAp+w541$2F0_vv%@i87^vX9YR&m)2P8QUNBL=e5oW$R=3;rW7Rd~If'
    '{Gq}&@08*7LCe54x}(^m7PD41&SC$*q9H=+V?%_4a&%Hg)C$%5Bu*Pa#<na#5<U4c-T#vN0RFfyx3iKn79X`!UoZy^'
    'X^CytuuA~?kJt~lo2##3Fqv~xd(Y%1ashYheTuN0FHKPo(ycb@L9RX|D^yvv_y&>aP8+ZBjWl%SP<(?myp3-FWCHU)'
    'up}M|CmTGhJomzZSM4IZs|;wAy#pYyb`fZp4vwx@mVwl~vp=EMOp<f8gSU-2EVtHbsuB#fdS~#xbNBs|H(sXFIJEF3'
    '?Qu4oV2O*as+#t|o2xPJ&TXe~rBgJ&%O-@DR@3@r=oj8nT=*FJ)hZ5Cv3pd@l*_?q-KMsI9io!VBE$z#qpIJvupNEv'
    '_tfdg6;i(ODJchrpP8YtFr6;faUGko1rF)+Xt{*k#V{@CPZf9(uN^kH3quP+39Sw11rQ@1hplT|s8z5cQ)Bdiklior'
    'U#x$?J}+_$>kP7BGC5J+tcHo#_t;Eq2<)HMAZaPhmNRLIDhy8LxWS<q5raD}q6|{!BOpk`Id9BxlGQpt;z`I{m1oHm'
    'L-PRs$7v|I6fb<rm%hv-A>V+v>&~?*S0OnnYexy7(Mn!(*ERkhbYpG@u~A1g5_rk7Dm|=inwIz+2}Bz+lj{Q5)&{Gs'
    '2*(kCV_|+lRps662o_qF(bMpU^On3TisMe}DRuXgMqjFx$%WRSIb#QTR|j1QfJe9#<ywrQ6%@aLH(d5!<2UEx$M{YE'
    'Lq&|99;R-MN2v|vd5|T%;u-nry2%O+C^9IzO_!E2q)nolZ3<myuiXCw7F@Z@;My3tc5DR%EI63H*@Pjw+HD^m<M=n6'
    '0dpv}W&B&p7SE&hFQd0)qg&^4+<H2dU>}m0l5jz<Q@y<HHE9$Umm<2%R%smLe!tEZhx72>RGz3<qhQLD{f#-DK_Cmp'
    'sJu?qRDf>fiF_(e=y%?lN>1BOTi>Jan~MquL>cGv;bnDcyTn%t<o)fi?~I|dugho`!Sh4gubVN{>nwOY*YLjsxSR}d'
    '!DbvOd@YqbQ%<!_3OE6U9-7-jx)?^2vaa>53+}a%sukW!6Xkp+4*XMcmpR|YP?H2-JS{i)eDi4O0H}Z54^OEs!}t^O'
    '^~>B#rLdl`%wBq<Ry}9QZd*>dbc(J5-6STEMi;PJSZpx*j*S})*~)!!4T7O${|8m0u6tSzP^H6BY@_)aB7wJ0A=IKV'
    'z>8Rn!mCTU!B9hwU|C!6-vSRR!##)2crGVVod&0D(I18&VCe0VIU~*wr9trI{q;8`BUH<Kgvu1D`uk%CV4#C3maEJB'
    '&NM_UN665sQK|?PfZgyXg!&)XP6ICUOOE?46dAFzO0W!tA}Q<UF`VN9=d9_6Bu^V$<`eAHz7zFXty{V504uTAzn;I+'
    't#Cq&2KvIs;l8ArUXaNx)dYF?xG(<%5-*n?hx-WUqJ4(G=-sI99#kh7bze43t(4I6p%Q9yiQt_o9qhr^d<r|}Uo#NW'
    'PBbi{80QO1IBEd_bQhnx6yOjf)WIouoBB}hKowq*-&KIzyAe2?S{60XZ2Tzf2rI9kBzcbR0OyU^j-D>(uB?a@Az)J>'
    'jI0GLF5;0iUemyTcF|w#!WgSJB%XD-;ddZU{^drRYq?aHBSrRxs^javXZ64m?ap8X&YoVU&07JBhA2tQ7VGFaTCkeR'
    '>{M7Ed96Q1U#<t5-RfC>QtU<b@hNdD_PU=!Wr@z<wd~6@_}K#FM6>_^rk2AhE#4B9RVfx=W=pDbcje@?9q<aRR@cRi'
    '$a5CP9-X|qXz+r$tz4+}J?hVbaQGjFu32FYFpAxJQ^eukJh5zzuI$(22lnei<M@DoWOJUk;AFXmsE#PJnNY<))>J$9'
    'mgaXE8iOju5I_U}wl22f=z4D}rU7jNerxcVMd#};jYWORpb@Z1dUDy5yk&0^Y19c1T8%?S)oS#XwbG~ijj+jkmQ2y+'
    'q;FS2$ItHL{Y9+A{M5LCwF2g=pV^M9CSF_p?Vy&jqCdb}-mA<ZIIg|Fg+AIHcVUtJL+S40E%ZTWMg6W3)W_hN<DY70'
    '9@D>Z*f=fO;Fea?|CI<PrPkK^s>7P@K_)GCsZ(P|5PfD2W13?KSmUS+1wH*^2bPQ<Y`5;pulrf(CA7KziN{v-0v6_V'
    'Z@rCE#cI6s+WzI@gJ1kc*ISA#YM{sZM3Y<8hifY(miqH9_1y;9hyuJZKEiH_YYfffZr}F>Zx0Gblr&y%P3|nP@uWw%'
    '9Qv@PfKIVHH}Bdh#FUtNZ&7>+^5dva%4{sLU}1hY`o{Osm%&*b?9d;=W89LI<>%1uJ9tnSrN2anxmaTdW;yoAeXn=R'
    'asKfFxrwAX#l4)jN6X!oe;1;&e<f=k&vIPI?iKbb9GYllJ!66;YUEsTqtUD<8b%V*gulDsEWv#V1h{sR^Nx^W>y`M2'
    'jkzf^N2fUn^Q2yO(lB}?#>{Nl84;U;zfK_n_z7Tf6@^Tx!$szkv6MYOc`1tdku9YEMT9pCd9-tpw~?SL>YStFf2XWr'
    'J8&bGV_Gkfpj<tt5($zycmJ_8g#WM(cC4X?#ojhE%4vrw;8a<=mUm4)N5BRNh{%q*^!%ht)P3p8ELwnCE%U)>yS;ET'
    '7*~qXUg-<Z@zdJDyJg1#3plRx#P*+9?seaBa(>KY_hq9UZKY8$ci{DwwSiW?hT<F<5F#a32b|CEKGS@aPlZlRe-S1-'
    '0|01rDDYf7D2Y|PC-Gd)jxydN?cy+{S5mzT`*P{iOnynZxln%YVl%n18N4o&k}oX%b(x*QBL>GFm(RWbJ?tbG0{#{m'
    'U%^9XDKay(6=DBme@GP>pHdN(@m}j+)hQe@*la~S3{0{(Dl-4Uy-8teb#`b#xqf3(lr&Di;g(+(B8wx=2J{;Zq+~}Q'
    'o2inw8{kyMM>eRn%&NM3JYvs3rf{Tu`>NsbDnS+)9A_yqO4m{IuPCg&KceSoep*fnCcNWD4M3EH3O3A$`e-PoT)RXK'
    'M!!t9&8@R`?c>I0<c%LbWhSao&k~c=G_9$#N7QurWNs9sPv8S02gHp5g4oCZ56|eOOWX5|Sf%+KRhp*cw$*QE<OtB&'
    'Y<%CN#a<=^nU@YY`n(VkJv6#^P`>SXZ89Y!=Wt|~TabwL0n0UKSm@zK&HS%BdWPCr<_9+^f*nN}P`R9pwj2bLeZ1C{'
    'xfFlYyMGe*xORc^_Jp=4O5fji_~g$1&;N-u40`ff%UODlEqo0e+H>{d`|qv*;TWvL@ODJG_`a;Fd<=oI@F6YnS}1;j'
    '-;kLL;kOgd*WOe)m9z{t>O}tF3a;)@=`UvV^$~!*c{A1}%eZ&itS#}~iJZ!tIObZz@+a6e<8c!&H^vPxC)Fs@i`k@c'
    'R{_SxeuSCj7=XrRT)=7+FB=wq8#oJCG!cP*=7i=FR<qJp2PUa+?VmcUol|~}4^+WsPZK0;t26j{yyjB=k4A+G<6+Bf'
    '+xPj3%AxJfmTGE<*c<XYrqGTMLWiq{g%$uB4VD^(;e5leCL{wqut~hZg@rPhN6!Z%mNYm#rZRk;3#Q_oY%JpI!U%Ve'
    'DRgvRHfD71|DfpqS~v?^c<bt$9%LT!KRCIioSnzOiS!@eo!l|JqCN1(HLh_)_2C9Xqn8~ewkzgfT^_=nTX)1R%nFz1'
    'Vq?&{p4V#nJtl|+1~5AJ=E{>*C(z)MD^ddtFQpR~LeA<XtgRt3ltj><SiiEo0}0i;CaQsj<3Fr#{@d`697X9T=_Je}'
    'vuKSYA?vpPxW+>iMPa8CSP-i;(oDkV4suUK)IE!%%Nf|jbUzh|!#A>*EoGYvx=CY=+QGu!qJ}#%n$jtO-Kb{YANsYX'
    '<<l1m3|nyZi!UK7{?wINpU&^p>y9S5?Fesjlc+r<=PgvikfxmA2B*!<XZZIn27nInYp;fD6y?H9jEgzd(Qh;}Ezlj7'
    '5sQ^ZD>hKUtFi(?C~?|8)6fND&{E)k)M#z#6auK1)Ww<`Vci)bz2w|#sk!TzBg&Wy9at)4WYi^Y*z9Thdc6lQgdu>l'
    'Xr$4NIhR68uT}2asGqv%KN|SkCRlK2#jm+8U0N<=eseBem8D<51-ghH^V-z`E^X(0$F%0BrF4VQPlL43kYb1x4Bz(a'
    '8}B09X=@Cx3CT%)fJ{PSquaVxPQK)BZs24x?rov)V^7KsrQ0$^HvlIcuAgOxYeNri&n}bipZ0j16wiT%dtiY=FwS;)'
    'w)zqRiNyCRArLtR_TRXe={0Kb%*~rCW!Y(y8~#eXp0(Dtv0K*{z>$lae$k;3ARhgjYf48wq=%Kf6eO5E)g!EqNe`OU'
    'k7Ltz)7CCJ!p^gN{b+b}zy+Nt0DDf39Su@yuH;&-rLJ9s;Zmlt%cK%OBv?dQg<}jE6*<YKQdcSebFH{C`##jwxiaUM'
    'x;n7(jx@<u?|TN8t7Exkp|e*Y(h1wyfOuKZk<GmFvJ&=>ysVeR)Jqj5Z9~VsPzjm9T&=w6P0&cLqJ&QW&oz<Nk@N=<'
    'Sr<U|S|0qUlhBGXuZpvgkQd46jUI7VC+|?aJE%vgiWjQY*ERu;WW@lWFLa##(Wq+qmz9OhAg{~%p+O*fbn9L)6<Ah#'
    '&T04EEo(N13(2Z+(NbU_3_cVOea9=N!e*a40>gMm<vC+A8Ws*{N^mR+H`u8)p%Bne3Bp;+sRvyX%W%GJE)W0v^E0Jh'
    '4Qs4^4dM^na>s=P8G;4=FMVK?LRdsS{w>KI*ow)xHD03f3)w_?K9ss@`VEv2rk>UgmDEBL;TBr{eF(Tu*s?dDkIZQI'
    'zz=n)`l`!qHTuC<{U=<WOLyPAB^fc?5zSeBv#x|J=JB{_u%>OCe~^fxR`il9-e7>^U4LhHiIl}k`Jc?jjT~b~3D1w@'
    '6N}PNF-pM~8){D{6mQX!fBn+Oe?BV7=ZgMUjLPv9T!EE9sVpwmQwo2d*cWSugu(A<3#LTh58mrB%TeQBwf_0v{~u*@'
    '?ZW'
)


@cache
def descriptions() -> dict[tuple[str, int], bytes]:
    """Self-contained ROOT class descriptions may be carried into any output file."""
    rows = json.loads(zlib.decompress(base64.b85decode(ENTRIES)))
    return {(name, version): base64.b85decode(raw) for name, version, raw in rows}
