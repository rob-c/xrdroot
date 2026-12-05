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
 'RooWorkspace::CodeRepo': (2, ()),
 'RooBernstein': (2,
                  (('RooAbsPdf', 0, 'BASE', 0),
                   ('_x', 61, 'RooTemplateProxy<RooAbsRealLValue>', 0),
                   ('_coefList', 61, 'RooCollectionProxy<RooArgList>', 0),
                   ('_refRangeName', 500, 'string', 0))),
 'RooPolyFunc': (1,
                 (('RooAbsReal', 0, 'BASE', 0),
                  ('_vars', 61, 'RooCollectionProxy<RooArgList>', 0),
                  ('_terms', 500, 'vector<RooCollectionProxy<RooArgList>*>', 0))),
 'RooWrapperPdf': (2,
                   (('RooAbsPdf', 0, 'BASE', 0),
                    ('_func', 61, 'RooTemplateProxy<RooAbsReal>', 0),
                    ('_selfNormalized', 18, 'bool', 0))),
 'RooTemplateProxy<RooAbsRealLValue>': (1, (('RooArgProxy', 0, 'BASE', 0),)),
 'RooFormulaVar': (2,
                   (('RooAbsReal', 0, 'BASE', 0),
                    ('_actualVars', 61, 'RooCollectionProxy<RooArgList>', 0),
                    ('_formExpr', 65, 'TString', 0),
                    ('_binnings', 500, 'map<int,RooAbsBinning*>', 0)))}

#: Native streamer entries, compressed together; class references are relocated.
ENTRIES = (
    'c%1EhXP4s2mgQd=E@pwatR;bPgB9L;<a#wA;l1#l-#!r`;RR&XtvB6odiao4Nn*mBIA<TX<3Il6uS!lBw_AVxP5k{='
    'ddzvKV{Q?~ORh~|%}gZGBxvH1Ex#6Qc6?aeroc-KXB>AsthoGeI|!>aSf%*LB)zl**2yY-mH@A_@XAMJPNj^sflr(M'
    'nJb33%bE^)8-D+A+u%<fj*~G4yv=<sVgb@e7p2J|Qx+R7++ptPs)Ir-h~qW_Cump06i!n17G5g3FCS&-;PhN->%@ZD'
    '(-EDuP^j3PIWbCbYMjgj!}d6CEgSHc2eEb4D4YB7NitI)hULp-OfT!A%{r~DKReQbzZxw#p5_d=JLa^*Ut{+x1V2I3'
    '>zDY*uy~TkS85g_%=A2SGC{rh2w$OxKk~0bdwE!^sRb|SCBX?t<@h)%qdY2?)&!?u3_Xp?N}4TQkstMryfM%U(1(L3'
    '$NGaY`)>{i$N&1zzkxvI#X-BdyhxPggG7nx4U{M&{wz_|R5!xKXMrOgW1_ietD+y^TzGCstOw@B(Oxt<xUj*$rAro1'
    '3CF35h#wAB@@Zh`CtRh<^9c50V#fNM6edtzYZge9Ifw6C8UthK!`&cOBOq4c+fun1|3ae?S|f`t<Ij7BXlRt6ndISf'
    'Io20921GtxwJ{P6MoKWX2#yQ+rva%v#6I6;2QI!HsM=V6&bkD0H}0t%fF50&XaY<tb!_02A)JJ(=EL#k(1ep&^W%Yv'
    'XET+;P~-5$131NpDmd7Kbxh>gd`84W8&S|(BYm8Z?6Kb(BoRQ{T$)aq>3q15gl7A%zg=*zdE4^sUR#S9yAF=pe!thH'
    'q|J7i6Z^7jLDfaqYII^+#px+lPxK2o?lXI=nUxg?(3q^z^J$_d=ya(d_#*2HzV~_PHjg<MMw()<$dfA|C-t(RkFF1l'
    '#8FMr*{pyMC6gRsGgyqgRks5oYmI9j_u5f%g?(ja63BVj;i1@|OPPohEaNCeabqqHcf@$nC}vmqJZQ(6UhvpNCnpkf'
    'R63af?J_<uV$PRcrt+cc?*7T<d|K3**WksWvK|kcIvkwpQ550_8&IfPt*kDpN0SFlt1>Q|y<nasp{@YOnvtj(F+{29'
    '?|Vg!Yg^$lX^|BucLt*v;%JlSixVN{>#pPWlFMKBWa>T5Xxlu`q7TbCnaRf!j!F`&Hn1P|CWb~;mYBBvepLPj!<j7{'
    '#YnwWfsqoEC|Ij}rdcO#MT)obI5Vl0HB79+oWWvuQ}m%3utd#ND8%~pe3&j(>Q=BC;~*n3H7g&>*O=;9i&>y-M?^Qt'
    '?r}%2xW_}TYU=B(j42+=?HYm})8^>Hz!yvIH|7H~#$793mnztYxmtGfcB;*EV+&3ViI>q-Q&O|5xtl66pasry4*1|%'
    'neZmJXr;Dm$p;jEFGC5gHp5K(bvu*A0&cpvlg{*^m2&V{EbJ78tf0&zvLbt5=TQc4%hva7Ld!s1Zz{Z;Jac4?j2`?e'
    'AzK2VInwY9=ASHqjUZD)k)yo}(QS|USigxW^QJ;5-emS?JH-WScCa%9DIC`EDwuR@&!2a`(w89;yhY&kL!XB0HEezO'
    'p+NZUzQ&V!EA+OGK7DBHz^KUc3Mt|qOSV`btj7A|;Y?Illv69qODg8=&^aeN7b{`T4hBBt80>7#BR$1r^Aoe^?6$I$'
    'FfX{l1`sKxyBgc*xx={yyHGpv>>wCrYR1M$5uZlw+l+9$O#$&KY5C3otK~<Xu?Mbh>eJdA8_L>;_EGq2^2G|fh8QCq'
    '5>fPdK(%<Yd~|U*aN0mH2mTNTA7G6D>|#59A0Hkmc5R(DfB?G_leX<vVihw}{VG16y%lPqWU~YCV>4!vP{-M<IJ*~W'
    'w{yz3+dVfsw&NL>UUxJp@*LO4;0~VPxy;^P0^hWUZ~Vb<aWdDSG+^fJhM5FAUD54Wwecu7oTzHTJTa#5kj7AgD|wRb'
    'pPgbS5B87Cu&LE?F26&_W&Brpb^*}kBv_w4?^OPJJ#@dn`^?9a=aP3n)L)=6)6XZbOnVQa#;W%NZBbK1fNzR%a6Te|'
    '=E<_x(}iQiPw{>-ENXm<_&;CW*oNIduCB4<4CEK!<w9Gwjcc~%R>473b?qovz(;8YaA5;<F;ERN*y&7wPsv!J=v4$g'
    'Q`*Z5JFiy#xOKGs4kL8~x)`kVMIqrzvyt%u=XDG}FPaMWESd(IG+fTs$Hk7xiyh8|IJns5=cBgKM0Rxj;M+1?3K!|d'
    'PB<_%ewSiq_Lv)joE*>*H7hzAH(eJKiq7$u30OPBA+Iw9JwU=HjwUI#R_IeQOI@eLv=Rt1NkV__T`cGQN%wC6pQw4a'
    '++O-GK-qkJ50rV2-tppC0Py5Y;@g9;Gx2(az@uq1@5)%~Ghk+C?!0ZeXK46J2>;CvRd=i$U58)YG5I^7J0`TA)OFF&'
    'Y9{54a`|FM0KUCQubFYY(l+9*q<Db8I$vC%e%k_!^?m^i_}T%`@;U*Yw)?-z#$|;asXz$1HaH%x7r>7O33X!egE_G|'
    't;n1dt!53F3}LN2VLj2=@e+JnXJ;Qqg$~%yMs;3oH_D1nf)`*c@9bq`vG=GL&jl<96<eP@p!?6QuiV*bz7GCk18$k4'
    'A3;-w6LkrOk(5DNd~TghPxr9v@=;)rSsfm;9hZ-XeoB|p=M6kIVR`E=I;#D&b@p^X)MtoP(9WBV85?~#iw>UU(>l(B'
    'uLEe!kkvxRpI!_tGd5fdk+)N%x^ixDyJ;l?b@Bem8z3$vuZt-z!qd?RxRm|r<gdSNXibAJKHYUq3D?%ug!6Det*Pof'
    's%|4jAE%Ur)_}0B_4*fgg9{YZ+zp}@TsY9$i?w-=QFk|NG=)?u*qDe3yr<H96hS9CkWhowWIxYKti?h%+LB}ol{**c'
    'Owx9K30vG8W7YM84n=gfk>2gOOWAW*H3!#9c(zN>D=T>RIZWi3MV;vmyE~D?x-Nj3y*{Kgg-~rBSN{5-G*!17kJ#PX'
    'BIbXvTHl6ywM&jFT122oJ!c3k+mDNAudck}Ni1evLs95kBRBs{bh|1vu%O`~0FOJUY&<^*Y9yOv6Bq<+ax6iVJrHe6'
    '%Q`Z_Eh+g#IkfvO9>*o!%j#yrfl^p2){t1V5<vpMJ<?4hV3m#G74xHG)Ne97gOTsHhc?b^KH?(pDdd^#Ze?YC{31;!'
    'S=I`XZHpa_aW`)cyQ%;kG|Ci*Rl;CDs!5TUhyfsqx#X)BSKWpLkL8<SO>N%Xvt|eXtMMKC0oYvY@r*QQ!S3UsGCY@`'
    'R~#XMb|NAPYb+b#Bcn3ZGzI++m)MDpF3{)WE?A+G@Ga(HU51p97K(Y$f$qb6vkAJ`)h&yya_7WZPH87_s@4&{+ikFP'
    'DO4wm&H4b~XnX;d2?h|qK1g~Ij@y)w7SKWkV6~TmIBH+Cy7By8tGhft*GsGejQ06dwGz7i*br^F<O4uv&8=7E149X~'
    '%IETsLvGb-GIAMM&G}w6#`sYjhHy_$ID*(syJT)Sn1l*Brw<+zXlWSxLdDV;fwr3oFP3H@IAlwss&yXD1#i_Yz|z>3'
    'Npvm%zM>}gpBISdS${;3c(dERjJ0%@GH^IH6(D0-n)8$gQDJS21SxK34<Us^#==a5$mfJ_u`HsDW1_Q`cgYT5w-e&='
    'sIxr$JX}_Y!q~8_9YMp5#2idlWw<le7xC9vUtH&9x{I9wIG*J!P>s!ljE0Gv2N>Gq-64AS=nZcHH_?f8Q^<*vv=zJm'
    '#mLk`+Lm=vszaS#lHqS;cp5^vnLOL^X$7D2k#TmEvG!6KM&iA|p9weetgr7TW2U1o2<HJ@qi(}Zl}%$G#TJEhCJ<if'
    '1jFi(1|BnS|1X-%^l38Ac&*;&P55}nNQJBfXOv*1z6h{)GZAG+ygNWuPSp|TDVcF3DkAPW&Ejs3tODO<B3@n`2fz?#'
    'L-^0sLPXTMa#=P#&-;K5b_RugZ070;&hzloWT2~xVgSv00{)tLwzemYkGo8U+c&e@X|$PVycm55JA#}raaomRj~YTh'
    ')AQ}YZP|gNQ}DqxO?(Z6b0MVm%eC#s3(iY|ds6$1FOZX%wt2(woumB-j1e8Bmq~|w5ZwoVo<^`p#zydv$p3qK5Te6;'
    'J%~YeII8WgaIe)Wv^szNZAZ%N#JyK$+GW4@f}Mdfld&@)_U%koZ*H|CjmZZ5C5GYns2)_&Xjr0}G_PMYnrG}%uye$='
    'dWWMT3XYoZ%5W^5XO~kRODdRTvc`l&FUHFxT^Mp?!D!SsnoJ^^qWCja;v<nvy;UyMV&Ft>%c8beEC~ip{vlj^Coo#`'
    'fm$b%4^M{8>GLcxQl@%w6VyE;``m{%dJ;9#5*ViU@VL?8>bkr4WY(Esr;yM`JqbfOg#(QNkW8a$w1Ih0wkAn<4or7#'
    'hvBt&Mp&DCab_ACn&}4C^TQ-p4noGHppSv0fA3lmKk@q9f(>Beb;h`WNbbO6QP$6!Gegf^n4vmvcz_ln&Z^NOW*qPU'
    '2+)cnHQuk{I}RB3^$4l)Vl}+K_m>FIWW`LWVh8-Nboq{ZFoUa>EVhrWA(%qw45n%&;U64)yUhlboB&p_F~O$J#QKVH'
    'CpZt999Sk@oRQ|Vo%Pc`i!4Jpo_Bqpv-6sKm_ffw^C?tXZK53%rQ#?ChCk{*?x3r>&JQsZP;y42qE?RCf#HUPkhE|E'
    '%!!{ejYR6CL>KL=A8bk$u04I{J~dagzqwEFJtZ2ATetG2yat)>LwFHl-a=Vb1<p-v{Rg#HhDm_B7meQ0AEfrz(cdlh'
    'EkYv+#NpfMZE4$_*G-#i&XRSX!Or*%f+3UWq?o!p4?XQ93=^U=?fs@E?Titv{jfHggMr(6(Z{uqR9Aw}$Be3jiAcvz'
    'OU9Sx!gQg&JMwK~%SV^0DH|Iu)T|V*?}WvY$aS&{X}jl5$w2^ok=G2ihY;yfa-4#y09fb(c4GZ$dk*HLz*&ebfO_!x'
    'GdwmjFMkLA+qeENkUJXZrf@Yf@*cSc%frKW^zsmLcbmISKg(ou4K33*_yVf4<Rq7!V)U)Xz5HFEIWx1DBH$e{J!eTy'
    'Tfa4#k>$%|B6@0wETA$OHywQV4mu4?x6T1!PU+n|V&KHD?6TZ<tBt6j4>LLNwv7#Db)diLa{!};MLBO3-~Q@6ME_mD'
    '<IV!s`S%vE)E@RfSU_ZT^yZnx>I|50*(~t2ni{6}9N6gY#R6)(P6gA)xzRfdNXizFT02lKpLxbM#gl0Z$C3u4XB+T;'
    '3qhxC6O_P{B&W}t%be#}0>4_~8P@A-n}A!ii>oeFv6ee~YZc~A5)~QZVmJL6&I6aWvIWx`dXOD(vgLOE-VWfzm@ch!'
    'TQI7E1wP}t{`m5+lJjMqo?|l_sOQ7ti%5nVwF+E6Toy?Om)<|6F@Pa4$AtY*j{$YyK8u=@gadE803d^P3XZ-MWPo9E'
    '9e@|Tw6o!2F-r*vI>&dLUX&lV{Vcyv<rGh-9$0*F+|IiLSO}XgBd0&}A$EVibjipJY;DVuS!dmPv7{S0_(;}qMA1R;'
    'p%}qPopY9%`n(>#Q^sw;MH&cl90|s`@WY{G`-vZiR~uvGMohZylIf!xkycUyrVcbX#`$aJbFyROHfaNvcoVx{;*;J1'
    'kA4WaaEBCc41{&8pX|AT>8VEk<g&+?R`cg&?}V@=wD=_vEqmS-JOv(?U1FyCItFcxR<JuvI3Lvs31)hhQlhgP!<CTj'
    'V1$fNoyW$<vmDs6XSj88r%3^mVyf!-s5WngABlkF58NS~;0y(fGiFcLmS-4lK5WI_Czl1mDbUz>+yKj6aLGP2wwv}J'
    'bBqHZ&)Wc9-0dxngwQrVBH|MI1AOW47beN7wbT|ymniaa`d+uL@{28$7~6Bb%7Z?W4i0^8izErW_+U}Xu@DnK8+^3{'
    'B~)+*b1WI|ZOI!Qt+REM$dD^OJi1)xUQM4z46ma-698bO{=IJfu1u3mJ>ptR-Zv51Q@{(n-C+B(XwuzG3yv@ARNYtH'
    '-xzS7GVfvisnrG^7*f<6vK0n9+oL>Yq}c1e{+^a?wZ8=poAsDdp{I&83rQiAZ)Nk|Lv9Ct<hOh*zb(OJaRLs!1eVit'
    'MvG`24?QmQ<J$<=r;)hFqGyzn{OWR--LlJ_x3|F{iB9*a_6*>73&4Vo?OHf#ioTmhMFWSS4Z9q6|7Gpj+tK{=qxQ5a'
    'aSMMkqh{M-?ZO_|$zn>*b9Psf1G<4(04%gofZ269_}3(=CAsA@{?JN3)H()~3e25I!C%wQ>Bqf+148Jdyuk1zawvhJ'
    'R6U*z*(PaC#?U6G{d>ROxmymuY8XR@l(V3*wRr5bLhIgJ<@Xdoe2I6iO)a`0m~?JeujK)&#zpA4qk8_+g9P46d-rj>'
    '!%DG2qejC;?7xJm@R?rF9o92ZbKGHKIW|1NUjZDJurQdf)z4`I%^2|d-EL?*NnmqUZUCFbGq97n5ZZmaK@&{AKuxtr'
    'OW)&7jddAMN9p7bJp5_Pz6S>0UNN9`u8hk@*WDLcbKbo`4F&`F4!fY!IU*2TX_%lsP%0!jlti~utUqUSvKdme13P(&'
    '179m<V>3*~p=3Jyy)@mxh8EguWl4Y)+C^BVmb-~J46y5dBHo0SZ1H-%=+8;^MN$5uNa@}Wpyu7b{&u6<N@wVOZROg6'
    'r$71uHbGxuCk3ae+k}7d;<zuR7Tfo@&UFX<yg70`>pzWzDOKW`aEYo}4D@VS_KSGPnFb2Om_`v5CRV`+xwf|459Lw3'
    'A1t~j&GaVH8h3^@FJ+auvu4P7ap&aW$y+20rZGs5^wz!#i)tbSUbaagkx7<fj?FzTDe8G%e`*7NyjwhQmeh8G#El8m'
    ';#)ZYBtt*>uiEfkS&{mKEGr40x5KsbM)k1IiBM`bB4tZgS#eYVMU=)*o&!LAYz`do_DXcy0TQ?rK&638adbm~8@nrV'
    'sp-cWV1CNBFY;=mjx*knpGRR#EX-rILj^@><PeH1X7t4NXQn_OLS8RG$YbN<6iCjpX`Nv_DDkhHg5&h2u;e<0r1gM0'
    '1J?2sfaP&MOkq;IpMtYeql+~oExO|eunUqs&0r^qK!Gf93??PIR9d7Mspxfr7oVL#&!k)e)r;C$KR~}19U2909~(N!'
    '%C+iP75)uo-t<8bF#7q-E%6vEUZ(zU&zxkNpNffkQ3TW~{uLg8O0o4)99JNn&3)o@6y0PadX?A&j58J(scjj`wT4jf'
    'd>J!10WKcP4fKq+*ILpgpSz?Igt^p5*y=@89|61t0eD$NzxOz_P<3f+_&K8x1txBKYGf*P;|ds&HV&3^mSnwW;O3(7'
    '{k&w4>oC%coGI|4RcOd5V8>w6Rw*{RR&prS_pG*)x2Z&}Bh~e+9D`*6JyGCCMY``AZV{5AIEl%C|KV-`FM7dWD(3*c'
    'B-<3-u4aMnIQz`~n4zbR#++=Wt)G3Jp_Fa{t47uqs_+81;S0LhbDT1#`bOJ4>g`3~ZSS2><fFjh$+=}L+zzlFAosm2'
    'T|dUPqQ=*a!1+=D^N~wYJEscZ*Ffrmo=b65`^oxvhnETYrPy!ar#~?_i5-r-zCSj%CGhBLCj6hz?KRQxJh!K!{g?V?'
    'oEQky(5~Z6ZUL7kSSMqBa5NkaAyo6{>B5ol!i+%@6=uUXA)WI*#sjoz!lN@?l#Ea-3}Svm-Y<?Ps@1H|&LJ6Nk<Q`I'
    'dn+ZE*E|<KB{cwu*Srnjt@f(`m+0*jH`RL>sb9;X;Zl5apJ!9+n1L>~D>OJqkuyXsmFBjmMWKOTjP~rr3qmbdGNpDW'
    'JY7wenf_wwy@FQ%CBkBHedzwO4pBBd`-ECi;;(3EiDs0K6Sb~F9V*k+U4db&RjTo0=XMF+;s&UYiqa}@R&Vo|nb?aw'
    'p|S-CXTw{beWOvuFw#@Sb*lkO?+n?O?Aojx7Iaz(<(-HcZ}R$n;*t@^mJzsf%h<j3sd^39Ezqj_y6Hv&2{Sk*yW_0|'
    'NG*DOT{S4Aa)Iqn;$@BrL7qh3AK%~AIKX@+GPLMB$XNKY^>JafSoDR-rRvCszu#yrOSs`ilh2{FMIpG$Hf%!xAZp+b'
    'v6kB&%0zZN?DaE-J-T%3rPnX%&#CnK$-lytd&!o-BPEA|z;281B{n7CK4Y|xNk_*mCK{gcNev2F%h|bsA!reKmnq9*'
    '($2wIwn^v39oz^)NHUb)t}AD?FP<R^L07nOHij25Vk3~4C>1&SZGXm7*B6Ny=J9)(j+6xW4@#_mZ-4?*cI|h;5+&6P'
    'oY^8A3!Z%!Zyt#=ha!mpB<06xTyk}q<LsV$JF4oS5C$;F79r87faY$b?nl**^y%W-E?$~fHa{3z8J=(;zkbdRweR9C'
    'L8}B@Ip|xOq8}S>{7NWDqTMgGZg7pXLDtJh+`RCohxQU@&d|bW)&7-ESohNrxz;SBZ|IhE7-j;}9NTaDof<Ef4Kk_f'
    '@U?8v>{KlqTr84Sw0~VK?;5?SSq>EBa@&w!3s#Tt&7Y92qKHT0iY~Se{aaNF{HR7$I*rSsCgh@;q*ZX!1(AFYcdzmD'
    'yT{$>fWv4FQa16;NQW`>l1shPGw=;xMw;RgG_wy`e_J`$0A2wweDKLxXY~hJ?Cizn>EXFMZ=JZ?@5jCV<?7H&CoJ6S'
    'sItuoU03<~e^ea`#ux6j#a*-4UjOyCRaV!w59)fC3cnxUsz+8^M0|jYwH0S*VLm1*pSLX)>%ET8ORAR6qcHV9?9_E%'
    'HkY0==AC~60e*r$94wwpBU<EGf6$uXJI8T~E_PQ=B_25>I3cvt=H-N=+9OoR7&*Hsow<MVmKPb#Fg!f1Fz<_7+_edc'
    'K^tT{L+nC{2Rq{oL(R(nylIud3&0nYjC@pAB1F!Vx7_NWlvCKDfG#GxolpMjEP=3O)iW!>UJ@+#oM>1E2?OI>*EaIv'
    'pz$Rf#jkZigrfw;hwpCvAon(f;pcL%9JDDgT2oQ8DFqK_HvrGB9e_)xQJ4#qW+KOv3MUKYu!-@P>=K(=T3UQ$ux<ZV'
    'nN`+%IU%KXb2VS|*X`I`P&!Q%t^I0jZd!YFMBNjSr<39sM7<a=q}8olP%_-_x=OoAY?d#(mxkv5RMmYCA)b<l4!505'
    'Ken?s0q&=f!}asBL2b2G|5P^U*obb&w0TvH)5&5<3-gO+#3moQwX*!?EszD@>D7vC0${bg;0`ToohFG6+-gj%>@Psp'
    'KJuslS$XOZ;}qWm*^tJ7LhN-Vc)HXs9*dcr3XpA0mYjBk4KA9|lYuBABxjN){(6Wmg&kgcj!CmOt7$!Ei%zZP@yQ!C'
    '%B4Y~QkYMhZ6Ki6E(C1-ei`%blR-7LUW$2G-h|VHNOtr@<dlsT(4xTgsHwIuCU%<hYieDt<OY&!x31oX{+sEBCJy^x'
    '@^UdtO)qI5vU1!Bkv&8t&KaP%t-%WOJW-ewic<V(4r`a|q(bPzpL_7dAz1WZ;VfwzY}%$@(-pXNz6s`ZZx@uf+3ehE'
    'oSZCycy{_-WmS2y_dW^4*-|sOs;;M1C2Nzi4yLz6zT3&@_zo^LaA!_%plWUCYI$;osm1#up?XoHBB9}{guW!CZW2m`'
    '_7ON1osxAYH?7BZ9fx9>4#ggd)=<nDPn2vKw^>#X;Gsg)gX6=Z?__#<?xu6#Wb}ROrZ2rg6t;>SeH5ZG7y=;HDsZt6'
    '!;NXA`Y3W=^)nLB`sha00PAK>mAk(xU1pY-^7h-KRpx}x!-YMN!pG(Tuj0?JDW@ud0L_y-(YDOZ?cUwF!<&xd5~^7O'
    'LlYZH39@V!e_|UQOwKSPfCzh&uuNC@99yd<PBuRbvD@VOlz|v+KTtCHSRqW*%$$Z@EP%Ty5>1jf!Kz7Z9n5l!;!nR-'
    '`e6?qz7?>V%`2so1f?lrPV0jZ&PsCW8O_l<&bSC^QED%tCue@SstYyQ35jC<lH`-(u(Q=g@gaTYQd8B>K+mEsM+3k+'
    'QgS{T|E(gb@gRch-`dM|HzvZMV1`GFok@~b<74cn$4K*;lSza-_M$0on4`jhTS8loVMZoqJ8yEFVSf84Wdh;EPR`gD'
    'yJx-P6PM@TDM(<grL99lcR0vnGs+B8@A^+A>#Ytlhyecjk}?<969Qcw=>t0^g+eA+Otev@wupz~*@ub(Q&{9fl0#0v'
    'R>qa^WrD)3X<rAUN9}Lxp4b9>Iyp$pG~FPZM}W@$&<3Q_1MY_#(D<_(@JsY6&s`sp>jvaAhlnA~^FGn_lU)#8sW?0f'
    '5hlCK*J9>C_^cFJXpN}M4Z=6~4`zhRP->}ncG$GWoQLOk`;qg3m$hS*8!n)B+`YI8rK1*&G#*LS7R>a>yX0a?AvY;s'
    'D?yyF$S^B!UaZo!!xVXinI0A--!_&ke_G7umHM>tR?G&)qg4b$H%#SD6{~r6ycaW}FuIDFS)c|r@n^DjD#I7YnCaQ('
    'VPfS)PHtD3W^8`WvzyG3$43yU@b`^E*-3l|CBh*X^TEDKj_KYfju~5exLd*-T@3U6t;~`2_2`)><fZa0-~U>GL*<pi'
    '5zLuka^aMX$@8V-Z8Gxfc;7Y&L|L?7<nQ+wQ%LseDG1AUcRJr)avPra6*>5j*Qeim3Rm&Q!?78ysd&eEh)YZt=<<le'
    'A{p)@y<O)$4vUm6utm<~mY3a`F<}qOzE3Fq?OtXnOXo?GZNpq%`mUJtlB2_*r*LNd*;b$_X=0^s;WO)2Gd<wq<N0_j'
    'c5#yBSAG$}3&(7c>xmL<|ERFtJsfODDs3?H9ruvDgbq4;9-9hc+FFezkr77a<>2h6Bcjt@JKk6U=u&cYmMc4@E+^6p'
    'gCWOvj`ND>#Be+8No+vX?2jeHg!PhX{t0+0JZ74Chz_m7&Sam6)tNaF>9WmkG;Ce<f%3TLw@@VODPH`N1-gqo7;O2s'
    'kq5+aakUCZC7PJ#YRYb)$U|8esYD)JpCb=FyCyMy6M0Z-5H1`I!NsF(iC(gIK~d2fxv}LIegNm#U5A~5&L1^`6w9WU'
    '2;MD52W34%ZN)dGYS3|pqNQXA9uttbLVj@<i0zQ6;?;#NeD#@eg74MixyR>JUA()k|LboOZF(U2e$!9QV(Eoj2YPr?'
    'Hl=;sbVog1(nZl1gLnAVsaOLug9;UE7;XQ5@49q7)%)z1fR8sEW%d<Ra;u%ErjI666t(?+2Drp6jLGhCTV@>)Jg8-Y'
    't{>Z8q@IDTS*Ar!FOGhruOsVR2<pjY$4JgvEDnPlh6)p&%XQYX(n;h@$r*T?!JGFs&RWs!^gs$bKMtQuAf^z2P09d)'
    'oy%o<?wH!5X1DLi^@58Sm>ZdYdIxH@6SW0D3?ZN0u$wRg^wY8-gfqEJ(IiPLrq?;cR_UK7jmbk(TT2PenI6`8K=fgq'
    'qvzodh|e(bZ7SO^AnYly8kQW|qu!2gKGbC_MA*a5#^i|dfITk+y{WWjq{J?bayXnYsYEHE0Sj_BxI@s}b)>RohG|Of'
    '<uNR1aAL<v7g!<63^4*gd3?ah#KFqbMOHY9?nEE41STNJEm4AInStlXhYBZPTOe$wSyY&@J2w!hp4f^SR=&~CGycPv'
    'R?hfemI)a|G|RoB3+|c0*6rqUI`{S`OaK46l7m^^lX~DntsQ>}3;=O;MUTY!jvOq%lCmhjk9LWwVuo~8=c%P}*%VVb'
    'POXH3#0=ZllALP^1wa_B7b$Ph(p~FMv|g=&uShwN(C4+IBJAILVU%HlhC)cppV+ZdH-rKgvhDrJ!=ad6d!vUp8(0Bv'
    'o}A>*OFVu|4)$}(GTSEX^4(Vay6bneGMWBl*lxk%nG34)eqamR#r(RLd<ZlEFQApn^13F=;c|6MQgEwnZA}|;)Lyn0'
    '={Qs!^OEJdSx}#1K^+9NFUG`kOzKMDY#(-OZPsVcX$zfY<I>L1*bZ=~ZS@-Bv%87C-a2>;oIaIvF9zRwe$M%{(i4K>'
    '<03TGj|7p!(XmmY>P4;SGyr8E7*^5%DDEi8P!hR#fTR=rns>7<OD*~9-8Id0W5#|A?3tCop0bF~fjwexDC=A0jd7`%'
    'sy4x*kwUj9a><M!=JfCnO3^L^)3#ys6Y<m1k3t057~X;aXPr_denQsUQJ?C6RxFxzT)v|r=L^b6*IjZh#`=eBd8uzp'
    'KXZh`-iEvOKAdD+*5k5(My_5rgljV@PSoXbO9owt<_h!acITD3{NVAtYGVI;MiM;W6c8gx?zy7vhdHT~$!go6t%oUk'
    'b<k!U>Qz9SOxmvdXUz_-IeSajQae0k0j9DVpm@DLEfX-Xc<6AcS?j02H9L@evzW@Z^$$-z9cERwb9uO&-Bh(9P8xL#'
    'hr%iVW6H_qTGTSXg7g$B&$+O1!0>%#@rIWUC&ZZ02cP_YkhXf^O-20BfZ{E}f~mT2moP!u>Y1!|tRX)0uu-WvByfv^'
    'U2s;E8gN80^W|~L=E)p%$x{Yazvn+Hmc5cbchilRj1b(H`oX(m{MyP~)KFcGU^rV5%_{yI<+mY?A^#bQ7pq~t7Lu<9'
    '&^EeD8F%#&=CzqA<(tCxh`HRKf>!AF`4i+5d(A|yK4c>Cp#FW6uR;n!AKG^5EJyQUU?QlViIi5S51B~vynHL@Vr@Q;'
    'p<4*lS;b+S7;>iWG)Q=<yJzDZ_+r0!IBlW6!h3o5xXHcSc27qEmEpCt>GVNaYfaAgVJ}EXfet2YgHoajFa`GKHTFHP'
    'u0QvFyuRR)d0T?~jeAJi?e*;%<VQhTBC8#$fGh*QW_^{HGc~B%75qFrb>4xjlftZFU7}=aQI%Ut=7^o@F{QQUc=lX9'
    '@9m{~RR0dMTHP0F*}KQn)hF2xl?cUdUMaamNGsKvJ|ZpGrKC2{Xzt@7|6RRFsOD#yb(^_-<rVF|86;3QIV<->HTN_~'
    '@=cP!yy8tucY={<LtZA7hZrH(%K2B|t-JIS=C7{f5lX(r;}`0QsJqJaNHx;>V_NYvgt1uc_q8Ho`V8d10A`og2wSX;'
    'OL-e@F0%UY9m4{X-O)qT0a7&O&jDqHexFXWI_Y<&^Kqy@nIIgf6p`!SA60Wnf*f{6>bXL8oE#e9g%=t~Ah84fwb>4E'
    '<|&r#L{HGuhG#RgjH#W?!mc-Y<xIYw&3IC4c-QTklg}n_FA>+U^lW0GM+OxhsSL<DG~Hw$HosaZ4oe+G*P)$<shQa2'
    'b*?n*Q4TUey-s^2O;de{6MNV4^xR!>0lLrz;Plu>s4$bEf-|hKz+&m+vk$_xI1f-^`l13>eu7w186K+*+|1CHYW$HA'
    'm{@Hml>Xfjg#1$U;|L^W1h$nq{d~U_j#v(|3$Q&Wq(pz*`9ru8OZ4%LZ(TmtnM}r)@ocJKEGj<N(x@>(f0Fx+HBiXs'
    'WlMfNaI)iNslGpOEymS)8*I22ZTrFJ?`>xAtT}*3AL?Oh!G^fK!Oh>tk^X;Y`M<ccoVZoG3L{#WmwUpz-2$LVYR{Mb'
    '_TnNEo|nSIn@EfaGY@wl^&DwzIlF$;I8xG?t!-c@>H#L*F6sqp=t#1@V#OflY+95su|lz<RUvdM*c3n9MW9~sBd_)_'
    'S7RWo)K1W9mk!#j?VkF<p6&96LU{>PfMF>Z(zS?SFjzyPwN(mUy~gm%4!|C4@D3+x1B7wo67VUvNzRgO)xnEP02a~#'
    '^)v>2?0ey|{pq=<@~^drbGjdyL%Mk(TUz3AZxq%-o0>|yQhjQ8PMH^bw$a6I&_N*_!csuot4{cbqhJV?!fb%D$CXTH'
    '=WOTOIzO(wgCe|2cop)ge|-p|))guN9AFGESx0;?IHC#d-K`V%woXL#ji^#kEyDeviZK7LR9dH>B@dI*#PbChPeUP+'
    'Q4YYZ%@JK87aoYA=8Lo8HmErpw;cORRt{z{E&*p4H?xUhxjQ^V=)k&K_dz6xu5%rKK>y=YS1_#0(QI)O(_Wj|izu7$'
    'eG|ZA(=%S9UIp|ct;X!D3V&@`CmLjFA!M;%xew!eySnnYrXp_}aK(JD8b`VKB=~;c`4W%rE(|~CxnWx^%vr&R_k77?'
    'Y(4@;TMFZ8J{W3PIkt{=8-@k*ue+Uhe%$T<rj@O4+XOS#-k}3WWl{n^9v@V*#;6JlQl0fh3=-cdyVJLO8-Dk4IM3#?'
    'xs~=<8VSqx%?p=X;I5||^S$5YLOpg$Kl5TkH~f32Vyb31>Z6lRXDQb;q!vWvwXVUmRjq44=Tfe?Iy9DVYKCJhN)vHA'
    'QF6$|d5_83OGqGzx^l+%$!^$Wy^jn09pN5~;{Bj-IPR`ZV(+D)RJsdxJw#^?ua}WsDeZbevHU(dW3A7!a&*RC@dTZ0'
    'S<FGH!!8|Kk4LDz=&Bqc8GZc2KHQYO5YOQQCeDrgkU!rG(E7H7*s$m%+dQDVrY={OS{MZIqOmRs?=tNd;U}on-Q)Q6'
    'a$5Bzg$L}F#_LwzqRSvLP`alG%|uNMU^AK#ih-aa2F)A1c)Ra-#8!Uh)PEY}D{Gr-3)K_l{PUH6z^N$&_;$cUUCXC('
    'u%@62ul!3X{Bkft<DZy?^p6>>PzphbK4EFKyI0i>(<X%s6Wz@W4&Y;^gU8h+tIN#^a~a|-)2*_LKD4qSRIzboS?RzR'
    'BV+ZGa`G#cBWl4nsWEOpM@qt`4w7A$QcxGxm>y(TRA}19?&!8jHn&`E8grQhgRhal40o0Q7&1_iUkBOKQT$!L_wSk?'
    '_#Gk)V@vae2xFWz#pNytRK7f*L#BI|q?DT7hj`eOkHOA~JmlhW-|ka^T`(o|I#`OCg|jSNFN;LIjK5L%u3lJn&rOFb'
    '^8AKo*h=$pV|L+@))ZrlVxo}f=dLG@funZ=L~_p3#ZA(Aqtg40b^i6@qi4Q9gRj?Qb~_Ur(g{-_%FC9_F$?rYU%un#'
    'dc6;-H2%dw*0}4XHPg{<G9C9J<Ed;Oyf49sn-$i0R^(fUA83hagYO(!iY_+mnU#N5s^PL1oGPjnju^;pYnpgpUGQ&t'
    'slw~+<PROT1(yu34_X@1=#Jx$TFhGAxJHA21tCKEBO$^;IXY=0qC&MkEvJnj<68zGiN1W9?!V+dfM4e2c2)Dn(xY}7'
    '@aB*qBQmWzb_qcLQuV{_=IU!0Os=`9zpvyb@<C7feTuMBC`*WgbgRvIk*g1j6>5xHe1k~#q~>dUBLiJI6yIPBZ{r&P'
    'nZW!HY>9`9lM5YI-uuOYSM4IZs|;wIy8|GwcM)iqE{?8OmVwl~yFVdnCegLp!P~|hmK(L2>I#P2{WJL9x##}LTV19?'
    '99sO6_Bb0(u*F4JQ%!r|t<{9{<hK&s=`_Xda!J0e)wF*z^b2n(E`ALCY88j6)H|wW%H`m*Zd2bthNu+12y-DsRP}ol'
    'w&SmSPu;HEA?2T(QgUGUxiT~!p)!>Qu4B@+;30D!FPE@(F+%bBQx#ssYlj4P5okf2e0#(C0K`ZnAa#u!Q3We&YK$Ea'
    'vilAD7att3&zs!Fy2BipOkR+M)iCw>AIZc<!2W3sqSmR|vL-E2gTbjhJ3N%4LTJZEl|kzK1O$mV>x&ysvRdcH90@B|'
    '<yq3D@H~kBavBP5#Y;Wq3okQC$T#5adULJHRY;EN+EE5*v|7;IvBv)cHs($U8+TPBftM_+!eMRGw1wwLAQH@Mz6W4i'
    '2kf@8IF2A33;i3Vs+@-z!$!*rdK&(4-I8}DVbX0srS5)0^rhOFTx<_pGiF$DchQvqc$7^$-HUOoisCo$hRgnI{N`Nx'
    '7{3{O=!nr%qx6k<)VXnbAJ!6H@r?X*-E@Tp6djg4rVC{ZX%n5TjuTyHuiXCwHe9*O;7SZ!KemHB78*)#gfL9idY!{#'
    '9RG$hU=GE$Ongh(;sr$iGJacZbYm{Zt*28N@{q)pgbR9|>g8>(Nu!9c6wqb13UQ3*{XSb9uETp%d2+^^MN@$sY|NP~'
    '0$DId<#VZ~0(2{H^iylXp!?QTvf56@`W}7XTvRw9r*S?XU3QnUi(Iux-ro-U&KSA|x~z5)IzP~U-Hf4LXTcNsX5byb'
    'Wo3X1gmJ9YYpL9sa;k6AzzHb!(cB)=#W0$bbFXhKxK|=oE4-B^#`;Yx_^0ftu>OsqF7p0FMke@t^Jwb;sDG4)r&O0='
    '@(K9{<l0N6v7WHZUbs<f-m_@8EhRRSrfNVp2}z{Ud8{50nzX)aW5*+=df!}wU?@5GLD#7JzAOi*($P4+(R>Y&z}u$~'
    'YS9?rMJz`C)ur5Eh|nWc(G~-@z=O(g&*3wk&x_7(lT}3Yham_Udb?!Ki1R~h5IlK*{q2+ys^vXGrAyAn`(p=Spo1<|'
    'YRkgTG(uI5utKZuR7I!&>_$Ez)PFlV4Y<uOIqthqWYo?m!7>zzbXqr$;T$(OXRQD%^0dKiK0&7TouJQYJ<4SVSed#0'
    '_58Km3MYhEaKL{Y?n|oa1)1DZO|T9h_ZOZ(;^org$N=G7BxmT0-i_++;p~QDo{P}b%SkO4E+d*t1n*SK!5)0gr?6w;'
    'H3K2;1j8bRvHpmNBMJzhySVhF0f!)=4o<_{)JHM{Rb)keR{=72BXBsi3?k5M{wVASJFnnMaxB#a&Kt2EKV8mUT@h)5'
    '$0R<2tOaZ?;?Qcmrh$L$qQCg1Vyw{=ImYdQ-+?^&mm6uW?NU9K6qp;TPOJys)kBqNZw4c9_RKnC-tt&1>=cDusezuO'
    'c&n+xNc{T9X#;8May`)O*3a^jW-sRemxx=l*ZmZ#OLPXWZC|G0&o&@0pbY>pwGvUGcuQ7S<#>>uEuG!FD<`E+(8ssi'
    'JvTch&p8--ba9@N!3XBHawF<{#Lt3o_%DX88Ga5hirsos#F73yxonTG)vw17)vpVU;{*PY&3VCsla)FubwruXq$>Wg'
    'raSq!Wqy~T(Wp}l0W|P$`(i7O?)SDr3Tl(^TSL!PbpFB8Skk8r8XlWwrWcvyEPIncAtpR%H4a%-tI=Q9%b)Hy!lv)5'
    'WJ)#{b-M~WarPYVFJdL;r{)c;6)}I~%yiv#;Y#(lgIdap{s3=zuhEClr2hUE`dDw$gH84it-Fu6(1%=A^}9w8kHK?|'
    'f4Y->O#dbzaayX$F0H2jkq9QOMr(c5VJ*)vn~_=S)T$$h0X>H?%?Sjo3Dkyyp8l}|OC}Ds8@uwWJoEjeHa|FV*os=f'
    '#=PE*+c;gSCAzQlFBc#D;y1eAmdGLkJ;pDXJc2$_Un#NFpR?5Wnq)Hu@W$i_*%a3pn#Y~o4|rc6E{-5-e7?HOEU@ur'
    '#<(2%u%>}dvAZ_!=oI2gOufG-y#)Dj#FH|chz!`6-y41N`{*m+tPXeR50MFONy+Qy(C)i<h#zOZM2FdUa|dQQ@yfi{'
    'yXB<tc!Ath)SMDN*4L+Gw&mXo(b>NiYaY*XT*&U@_bN3svFdt8hsw^eYsHSov%X*$i%1jx-UVk#_DdkZy%Sw`1u3?E'
    'nR^h-O@%(X%qf^B^)b_?(JRtsddtj+xCH(xK?Lv<z~V0P*>abS&ZiSGcYg9x6!Rln$iT}I-Yn$N&PLxxg084@j*kDG'
    'vW9fvMl4UaUm`*IMqVWnB-h;i+m<2xn=#lihCUX5OJ<bUj?%!Xvi2<RNIu8F2Jxtn9kKNMgeB^}^<@?-LamnlV6;6x'
    'C=AAxVzgKK;&c48e(-IXNzek0>pZ#rCzg9XaGYEpGuZ>#Xvf+a)XW`xy=85vm9L>VM~8&q6lz1(AMl(huEwRqr&gc@'
    'lbt~TG`ddkTp}b2HM}o!Y~GGC-U8)jF@-Cs(Sy8P`V3uIIz4Q-Fn2TA{KO1imrctTmi~5|ol-{(jy*1)`@nnHNiKN&'
    'Ei%4>hwf6KXGjzwe{vwKii}U`sLFV+{jcgJ95UE!N4+#mvN)=8{ex$d#?<=k(17xT=CmYgTmi!^zsyG$N1O@jHyT)y'
    '9eX5GC2u#tsV*Pcbgt#9s=LP{_Wb1%j<kPYGdx};$N+=mDo4ke1|t88!QT5LdXD0xN{Tn(T@NAvQ4%WHC@bh=;ka_`'
    'l5;rz&1Bo$I_uOw3O+3he&m#$szyD_bV}2*rq5nM)8kV4afmvB4~QO6Z46k5ed7P}j9ysUo@c};<a5rll$L3$-_FPp'
    'q;k2$zE27LY#3HvI^gIFd{ppK=-xs3w&%6UloVZ~v0bJh5gJ2=ZOyRo!;PAS-)8g-cXIR(Zc+pi<ussnIT>v^2s-z8'
    'tt)+L{%G`mCGK%$f%5hFjyFc#-*@=r&i?QJjWi5;^4iN;evd8uO&r>D_2&EUt^nZ}t|RbvM7jCCqN;oh!3zH&E%DkY'
    'eu3YxG8e*c7hb5p>2fM-X>8n${=yYpy^+E%X7mpbfW3J$)+IxGcG{dR`Q3?>WFd~b*RcHwvSvIA@p5C_0CQ4{A-$MO'
    '8Fy7+Z0tvvS&jo}Y{q%4?&M^{!fk_R9*ZTT(9fJwY|?60Xmwzc`bPiMUF}@*b6l_nggrx$kXC2-^LWjr{U41AHO52A'
    'ZQJ+x3d*7F&6a9vh}atnJG$735`34fMff%V8coJIj==dwU{6REcwo~+la25dFps_;Ml30CcuW=eIyX$kyO?;?--8kE'
    '5MAu*d`#Tv+5bY*|Fv-zQh4hcn?9^O<bH5+%XvG8ffE@xzB{=Sctv~gmwQ|jsMLoYj*LELoZPPHgLQd`bZ_j4J(v})'
    '%!TH#eLb(W%zI1_4-R2;?#-1at8TE#rdFf|7+$ANSnzqPkFd5!$WRiYKyv+B<sD3_-ZfDRE*$@6y!mg#KXMdhkfKsB'
    'kIbMwj)tw<!Q&o}P!xrcrm!JaA<|62=MFL_B4W>CsY(`-nC>NkID9MivZZZvUN>#75gjb#7B$=zqbW=Y%tkf){=nCo'
    'kxySZIBLV)FTI4UxKmGL{JMZkuREG#+7Zs=ArU<#>nm0xuuM704o{n#&+z9i27nInD_6rcigKw;ObB_^(Qh;}Ezlj7'
    'F@u%ID<)XQYqA1CC{gO1Dd>XHXe;nvB3fIz_#onvx>$1~>^nn6FL{qzYVJDbs50ha7q$u+Y4sI1Z1$9Wz1{;DLKDDQ'
    'G*alsoJ%96&nmMv>LoYzO9OvPf(3_G`kL#~W#mTYH|Nq_T?X`9po^#pr(GT3)^^W#mDZe8&NOMg6r%X17)MpX@NK_+'
    '<6U$swI}eJki0km$RsQ@d+lrI<V)`622Q4v{uVBN{7KoNbX&IM0pO&|4sy(BZRkVs?9qk6X^$sJ;T&vwh8DO8#@VjG'
    ')Lud$(ZpUQ1R}@4{u?(ly+#e5YxCwxTXx3efxi;3XRW<$?$(V3aO4uE-(YA2h)4hCn$mF}>0u==1q;lc`Vm&glo!qF'
    '$FXU<X=@i85!YG1el#*Z;JnThgq)KTN0Ss=E4i0zsq2(rxRh@0vgssP5-h6h!ZD7FikxIq>8q6gxprKc{U7@3+}ZO>'
    'Ume(aM}}l-_nd*1+C-)-boGlwCTTkxP+b;uWV5ezSxNiHx~!MP)Jqp7WkbikSPh%NT&<kxP0&d0qJ&QW&oz<NkqU%R'
    'u`Yn@^#b_OAfXkdUlnIFDQ}X?7dztaZo#2=cTkTyt3Ie!Uugmysj2}$U+6gfqfylhFFOm#Ag|l{fgq4MdUP+C3T&%A'
    '@3Q;vwl$Z>`BcrgXe%%f1|Ld?f#VfZVYAPSz%brXea@JSN5uo05*&+C8|>1WPzY$G1mUce^n<R6XIcL?Ux5Gp`I%Dh'
    'hBel{2Jwd;nQ<XWhGB#M3lEIa2#ZROf49gS*ox_-Jz1jm3)w_?KeW1P22GR@c0TPLYN>@L!o#-%`!H~yuw{QfADfZ%'
    'zz=n+`l`!qE%w1z{U^0N7k1x*B^5Q?6`C{pRznF{%o7R0V9nUrz%Us@RP>@d(WHUn-FRnriL}M)3_O{QTXBpXB|JYC'
    'pI8(^#h4Sm*ie5up?I5`{_#s6|M{pyzdQD?7?tBIxB@$YQdw-guQdKXRbQ+fA_l*s!<&+W0C=z0EJuz10rgL)J)bO='
    '?f&FiQu=}NT3^hgbfx|2P{<VBWnWx^cgBZdq2{y~AhEK%*1LUrqjDEv>i@yJ2qP(d^L^@r8smr?*z?EkB23a>?;@O+'
    'kn4ah{A**~R_CoJ3qYX%bfb7wxy_h`k~jTVT?2=_J+}D;08nWog2|W?!&7J#e|9V3&r|5H1jY^QzLPJunlvvUz_WjU'
    'W+Yt!1@g$}GXpC%P#+)clU(8H`I?<zf?!67Zs(et<1dIVMw~x77yll&)S>!^k2*T2=xD4LN~_%&ESD|bQiFfEJ1)A{'
    '&E9w-ZdwjZ8T!cGQemvy`3OE{-7J1Z)>;qc8sDz&Or3HXc>GYENlJSWN@gxdQhQ!#b*?UO_q|w7_6O<Z*g$*(+e^!?'
    'hQ<tgtc*-nZy6eTgtvgpy%5pHL5)vpl=f}(FP%%s2mJSKFU|9xitM=%GS|vw$0{^otCV<_lL&wOZrMLUA}Bh$F`|&r'
    'M?J_2G83Nxn!Vpf67M)i<ZD!J%p)Iqo{Qrd`4Y$jgAQ32mD6YD5hX$F))tcWb_9_?{nyaLqC^Nds`4P~&5izr2N`xM'
    '{Te+iVX)>y^d$1|q#B)AY&svWM#9|<s{WU#-d&QeTo>Ldf$Sn#(uo>h$3&N0jKKTdUPwg)l|Zg(Q0p=8y7cGCixRl@'
    'm`CH>=$#TE6>`-#d;-_z35ciJ#yy<}Pm-KIZ!UA5W9dgXniOlfv$s}Z9u&h3#lc}Dt&P)%+q3A{UP(8<qXH`oc@iAe'
    '(^xPp7Ik25yd<X$Y~5hY*a0%EW+*|UD=@K2HH72=5j;`6wdnw!dgou%_5I3~V7$XsKtE*^<BJdi#ZDfkRffIF`w;Yf'
    '{Vu9A)L+JIDhT>mDXqAbSJ3nueDtnl7EifWE_LH;A9;}R9UP=$2a$TcM4ycs6Kekxt!-O{kys|pOhd~WyhAE*AzHIC'
    '6u%l}&~wc?nPd_1(ydTEyx#Kyy2}Os^>Tck*-Gyi*lv-+|NKA2#;Y6'
)


@cache
def descriptions() -> dict[tuple[str, int], bytes]:
    """Self-contained ROOT class descriptions may be carried into any output file."""
    rows = json.loads(zlib.decompress(base64.b85decode(ENTRIES)))
    return {(name, version): base64.b85decode(raw) for name, version, raw in rows}
