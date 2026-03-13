#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import json
import enum
import argparse

try:
    import orjson
    USE_ORJSON = True
except ImportError:
    USE_ORJSON = False


class CodeStyle(enum.Enum):
    Basic = "basic"
    New = "new"
    CodeLib = "codelib"


class ReturnType(enum.Enum):
    unsigned_int = "unsigned int"
    void = "void"
    bool = "bool"
    int = "int"
    uint32_t = "uint32_t"
    POINTER = "void*"


class CppMethod:
    def __init__(self,
        address: int,
        name: str,
        *,
        class_name: str | None = None,
        comment_out: bool = False,
        code_style: CodeStyle = CodeStyle.Basic,
        type_: str | None = None,
        default_return_type: ReturnType | None = None,
        is_static: bool = False,
        is_constructor: bool = False,
        is_destructor: bool = False,
        inline: bool = False,
        comment: str | None = None,
        args: list[str] = [],
        template_specialization: str | None = None
    ):
        self.address = address
        self.class_name = class_name
        self.name = name
        self.is_static = is_static
        self.is_constructor = is_constructor
        self.is_destructor = is_destructor
        self.inline = inline
        self.comment_out = comment_out
        self.comment = comment
        self.code_style = code_style
        self.type_ = type_
        self.default_type = default_return_type
        self.template_specialization = template_specialization
        if self.default_type is None:
            if code_style == CodeStyle.Basic or code_style == CodeStyle.New:
                self.default_type = ReturnType.unsigned_int
            elif code_style == CodeStyle.CodeLib:
                self.default_type = ReturnType.uint32_t
        self.args = args
    
    def __str__(self):
        parts = []
        
        if self.template_specialization:
            parts.append("template <>\n")
        
        if not self.is_constructor and not self.is_destructor and self.is_static:
            parts.append("static ")
        if self.inline or self.template_specialization:
            parts.append("inline ")
        if not self.is_constructor and not self.is_destructor:
            type_ = self.type_ if self.type_ is not None else self.default_type.value
            type_ = type_[type_.rindex("::") + 2:] if "::" in type_ else type_
            is_pointer = type_.endswith('*') or type_.endswith('&')
            if is_pointer:
                parts.append(f"{type_[:-1]} {type_[-1]}")
            else:
                parts.append(type_ + ' ')
        
        if self.template_specialization:
            parts.append(f"{self.class_name}::")
        
        parts.append(self.name)
        
        if self.template_specialization:
            parts.append(f"<{self.template_specialization}>")
        
        parts.append('(')
        
        arg_parts = []
        for i, arg in enumerate(self.args):
            processed_arg = self._process_arg(arg)
            if not processed_arg.endswith(('*', '&')):
                processed_arg += ' '
            
            if i == 0 and (self.name == "__ct" or self.name == "__dt"):
                processed_arg += "ptr" if self.name == "__ct" else "disposing = true"
            else:
                processed_arg += f"arg{i + 1}"
            arg_parts.append(processed_arg)
        
        parts.append(", ".join(arg_parts))
        parts.append(")\n" if self.code_style == CodeStyle.New else ") ")
        parts.append("{\n    ")

        comment_written = False
        if self.comment is not None and '\n' in self.comment:
            parts.append('\n'.join("    " + ("// " + line if line else "") for line in self.comment.splitlines()) + '\n')
            comment_written = True
        
        args = [arg.replace(" *", "*").replace(" &", "&") for arg in self.args]
        if not self.is_static:
            args = [self.class_name + '*'] + args
        type_ = self.type_ if self.type_ is not None else self.default_type.value
        if "::" in type_:
            type_ = type_[type_.rindex("::") + 2:]
        if self.is_constructor or self.is_destructor:
            type_ = "void"
        if type_ != "void":
            parts.append("return ")
        
        if self.code_style == CodeStyle.Basic or self.code_style == CodeStyle.New:
            parts.append(f"(({type_}(*)({','.join(args)}))0x{self.address:08X})(")
        elif self.code_style == CodeStyle.CodeLib:
            parts.append(f"code::Func<{type_}, 0x{self.address:08X}, {self.class_name}, {', '.join(args)}>()(")
        
        call_args = []
        if not self.is_static:
            call_args.append("this")
        for i in range(len(self.args)):
            if i == 0 and (self.name == "__ct" or self.name == "__dt"):
                call_args.append("ptr" if self.name == "__ct" else "disposing")
            else:
                call_args.append(f"arg{i + 1}")
        
        parts.append(", ".join(call_args))
        parts.append(");\n}")
        
        if self.comment is not None and not comment_written:
            parts.append('\n'.join(" // " + line for line in self.comment.splitlines()))

        result = ''.join(parts)
        
        if self.comment_out:
            result = '\n'.join("// " + line for line in result.splitlines())
        
        return result
    
    @staticmethod
    def _process_arg(arg):
        _arg = []
        depth = 0
        i = 0
        while i < len(arg):
            char = arg[i]
            if char == '<':
                depth += 1
            elif char == '>':
                depth -= 1
            if depth >= 1 and char == '*' and i > 0 and arg[i - 1] == ' ':
                if _arg and _arg[-1] == ' ':
                    _arg.pop()
                _arg.append('*')
            else:
                _arg.append(char)
            i += 1
        return ''.join(_arg)


class CppTemplateClass:
    def __init__(self, name: str, template_param: str = "typename T"):
        self.name = name
        self.template_param = template_param
        self.specializations: dict[str, list[CppMethod]] = {}
    
    def add_specialization(self, specialization: str, method: CppMethod):
        if specialization not in self.specializations:
            self.specializations[specialization] = []
        self.specializations[specialization].append(method)
    
    def __str__(self, indent=0):
        indent_str = ' ' * indent
        simple_name = self.name.split("::")[-1]
        
        parts = [
            indent_str + f"template <{self.template_param}>\n",
            indent_str + f"class {simple_name}\n",
            indent_str + "{\n",
            indent_str + "public:\n"
        ]
        
        if self.specializations:
            first_spec_methods = next(iter(self.specializations.values()))
            for method in first_spec_methods:
                method_parts = [' ' * (indent + 4) + "void " + method.name + "("]
                arg_parts = []
                for i, arg in enumerate(method.args):
                    arg_str = arg
                    if not arg_str.endswith(('*', '&')):
                        arg_str += ' '
                    if method.name == "__dt" and i == 0:
                        arg_str += "disposing = true"
                    else:
                        arg_str += f"arg{i + 1}"
                    arg_parts.append(arg_str)
                method_parts.append(", ".join(arg_parts))
                method_parts.append(");\n")
                parts.append(''.join(method_parts))
        
        parts.append(indent_str + "};\n")
        return ''.join(parts)
    
    def get_specializations_str(self, parent_class_name: str, indent=0) -> str:
        results = []
        
        for spec_type, methods in self.specializations.items():
            for method in methods:
                parts = [
                    "template <>\n",
                    f"inline void {parent_class_name}::{self.name.split('::')[-1]}<{spec_type}>::",
                    method.name + "("
                ]
                
                arg_parts = []
                for i, arg in enumerate(method.args):
                    arg_str = arg
                    if not arg_str.endswith(('*', '&')):
                        arg_str += ' '
                    if method.name == "__dt" and i == 0:
                        arg_str += "disposing"
                    else:
                        arg_str += f"arg{i + 1}"
                    arg_parts.append(arg_str)
                
                parts.append(", ".join(arg_parts))
                parts.append(")\n{\n")
                
                args_call = [arg.replace(" *", "*").replace(" &", "&") for arg in method.args]
                full_class_name = f"{parent_class_name}::{self.name.split('::')[-1]}<{spec_type}>"
                args_call = [full_class_name + '*'] + args_call
                
                parts.append(f"    ((void(*)({','.join(args_call)}))0x{method.address:08X})(this")
                
                for i in range(len(method.args)):
                    parts.append(", ")
                    if method.name == "__dt" and i == 0:
                        parts.append("disposing")
                    else:
                        parts.append(f"arg{i + 1}")
                
                parts.append(");\n}")
                results.append(''.join(parts))
        
        return '\n'.join(results)


class CppParentClassInfo:
    def __init__(self, name: str, class_size: int = 0):
        self.name = name
        self.class_size = class_size


class CppClass:
    def __init__(self, name: str, *, parent: CppParentClassInfo | None = None, class_size: int = 0, code_style: CodeStyle = CodeStyle.Basic):
        self.name = name
        self.parent = parent
        self.class_size = class_size
        self.code_style = code_style
        self.funcs: list[CppMethod] = []
        self.func_signatures = set()
        self.inner_classes: list['CppClass'] = []
        self.template_classes: dict[str, CppTemplateClass] = {}
        self.template_methods: dict[str, list[str]] = {}
    
    def add_method(self, func: CppMethod):
        signature = (func.name, tuple(func.args), func.type_, func.is_static, func.is_constructor, func.is_destructor, func.template_specialization)
        
        if signature in self.func_signatures:
            func.comment_out = True
        else:
            self.func_signatures.add(signature)
        
        self.funcs.append(func)
    
    def add_inner_class(self, inner_class: 'CppClass'):
        self.inner_classes.append(inner_class)
    
    def add_template_class(self, template_class: CppTemplateClass):
        self.template_classes[template_class.name] = template_class
    
    def __str__(self, indent=0):
        simple_name = self.name.split("::")[-1]
        indent_str = ' ' * indent

        parts = [indent_str, f"class {simple_name}"]
        if self.parent is not None:
            parts.append(f" : public {self.parent.name}")
        if self.code_style == CodeStyle.New:
            parts.append("\n" + indent_str + "{\n")
        else:
            parts.append(" {\n")
        
        parts.append(indent_str + "public:\n")
        
        for i, inner_class in enumerate(self.inner_classes):
            parts.append(inner_class.__str__(indent + 4))
            parts.append('\n\n' if i < len(self.inner_classes) - 1 else '\n')
        if self.inner_classes:
            parts.append('\n')
        
        for template_class in self.template_classes.values():
            parts.append(template_class.__str__(indent + 4))
        if self.template_classes:
            parts.append('\n')

        if self.code_style == CodeStyle.Basic or self.code_style == CodeStyle.New:
            var_type = "unsigned int"
            var_name = "field_0x%X"
        elif self.code_style == CodeStyle.CodeLib:
            var_type = "uint32_t"
            var_name = "field_0x%X"
        
        field_start = self.parent.class_size if self.parent else 0
        for i in range(field_start, self.class_size, 4):
            parts.append(' ' * (indent + 4) + f"{var_type} {var_name % (i)};\n")
        if self.class_size:
            parts.append('\n')
        
        template_methods = {}
        regular_funcs = []
        
        for func in self.funcs:
            if func.template_specialization:
                key = (func.name, tuple(func.args))
                if key not in template_methods:
                    template_methods[key] = []
                template_methods[key].append(func)
            else:
                regular_funcs.append(func)
        
        for (method_name, args_signature), specializations in template_methods.items():
            first_spec = specializations[0]
            parts.append(' ' * (indent + 4) + "template <typename T>\n")
            parts.append(' ' * (indent + 4))
            
            type_ = first_spec.type_ if first_spec.type_ is not None else first_spec.default_type.value
            type_ = type_[type_.rindex("::") + 2:] if "::" in type_ else type_
            is_pointer = type_.endswith('*') or type_.endswith('&')
            if is_pointer:
                parts.append(f"{type_[:-1]} {type_[-1]}")
            else:
                parts.append(type_ + ' ')
            
            parts.append(method_name + '(')
            arg_parts = []
            for i, arg in enumerate(first_spec.args):
                processed = CppMethod._process_arg(arg)
                if not processed.endswith(('*', '&')):
                    processed += ' '
                processed += f"arg{i + 1}"
                arg_parts.append(processed)
            parts.append(", ".join(arg_parts))
            parts.append(");\n\n")
        
        for func in regular_funcs:
            parts.append('\n'.join(' ' * (indent + 4) + line for line in func.__str__().splitlines()) + '\n')
        
        parts.append(indent_str + "};")
        if self.class_size:
            parts.append(f"\nMC_CHECK_SIZE({simple_name}, 0x{self.class_size:X});")
        
        if template_methods:
            parts.append('\n')
        for (method_name, args_signature), specializations in template_methods.items():
            parts.append('\n')
            for func in specializations:
                parts.append(func.__str__() + '\n')
        
        has_specializations = any(template_class.specializations for template_class in self.template_classes.values())
        if has_specializations:
            parts.append('\n')
            
        for template_class in self.template_classes.values():
            specializations_str = template_class.get_specializations_str(self.name)
            if specializations_str:
                parts.append('\n' + specializations_str)
        
        return ''.join(parts)


def parse(
    symbols_json: str,
    specified_class_name: str,
    commentout_duplicated_method: bool = True,
    inline: bool = True,
    default_return_type: ReturnType | None = ReturnType.void,
    class_size: int = 0,
    code_style: CodeStyle = CodeStyle.New
) -> str:
    if code_style == CodeStyle.Basic:
        replace_class_map = {
            "boost::shared_ptr": "mc_boost::shared_ptr",
            "not_null_ptr": "mc_boost::shared_ptr",
            "std::basic_string<wchar_t, std::char_traits<wchar_t>, std::allocator<wchar_t>>": "mstd::wstring",
            "std::basic_string<char, std::char_traits<char>, std::allocator<char>>": "mstd::string",
        }
        if default_return_type is None:
            default_return_type = ReturnType.unsigned_int
    elif code_style == CodeStyle.New:
        replace_class_map = {
            "boost::shared_ptr": "mc_boost::shared_ptr",
            "std::basic_string<wchar_t, std::char_traits<wchar_t>, std::allocator<wchar_t>>": "mstd::wstring",
            "std::basic_string<char, std::char_traits<char>, std::allocator<char>>": "mstd::string",
        }
        if default_return_type is None:
            default_return_type = ReturnType.unsigned_int
    elif code_style == CodeStyle.CodeLib:
        replace_class_map = {
            "boost::shared_ptr": "mc_boost::shared_ptr",
            "not_null_ptr": "mc_boost::shared_ptr",
            "std::basic_string<wchar_t, std::char_traits<wchar_t>, std::allocator<wchar_t>> const &": "nstd::wstring",
            "std::basic_string<char, std::char_traits<char>, std::allocator<char>> const &": "nstd::string",
        }
        if default_return_type is None:
            default_return_type = ReturnType.uint32_t
    
    if USE_ORJSON:
        with open(symbols_json, 'rb') as f:
            symbols = orjson.loads(f.read())
    else:
        with open(symbols_json, 'r') as f:
            symbols = json.load(f)
    
    classes: dict[str, CppClass] = {}
    
    filtered_symbols = [s for s in symbols if not s["symbol"].startswith("__ghs_thunk__")]

    for symbol_ in filtered_symbols:
        address: int = symbol_["address"]
        demangled_symbol: str = symbol_["demangled_symbol"]
        # symbol: str = symbol_["symbol"]

        type_: str | None = None
        class_name: str | None = demangled_symbol
        args_str: str | None = None
        comment: str | None = None
        is_static = False
        is_constructor = False
        is_destructor = False
        template_specialization: str | None = None
        is_template_class_member = False
        template_class_name: str | None = None

        if '<' in class_name and '>::' in class_name:
            before_template = class_name[:class_name.index('<')]
            if '::' in before_template:
                outer_class = before_template[:before_template.rindex('::')]
                template_class_start = before_template.rindex('::') + 2
                template_class_base = before_template[template_class_start:]
                
                template_end = class_name.index('>', class_name.index('<'))
                template_specialization = class_name[class_name.index('<') + 1:template_end]
                
                after_template = class_name[template_end + 3:]
                
                is_template_class_member = True
                class_name = outer_class
                template_class_name = template_class_base
                
                if after_template.startswith('~'):
                    is_destructor = True
                    method_name = after_template.split('(')[0]
                    args_str = ""
                    if '(' in after_template:
                        args_str = after_template[after_template.index('(') + 1:after_template.rindex(')')]
                else:
                    method_name = after_template.split('(')[0]
                    if '(' in after_template:
                        args_str = after_template[after_template.index('(') + 1:after_template.rindex(')')]
        
        if not is_template_class_member:
            if '(' in class_name and ')' in class_name:
                args_start = class_name.index('(')
                class_name_part = class_name[:args_start]
                
                if '<' in class_name_part and '>' in class_name_part:
                    last_open = class_name_part.rindex('<')
                    last_close = class_name_part.rindex('>')
                    template_specialization = class_name_part[last_open + 1:last_close]
                    class_name = class_name_part[:last_open]
                else:
                    class_name = class_name_part
            
            if '<' in class_name and '>' in class_name and not template_specialization:
                class_name = class_name[:class_name.index('<')]
            
            if demangled_symbol.endswith(")"):
                args_str = demangled_symbol[demangled_symbol.rindex("(") + 1:demangled_symbol.rindex(")")]

            if ' ' in class_name:
                is_static = class_name.startswith("static ")
                if is_static:
                    type_ = class_name[class_name.index(' ') + 1:class_name.rindex(' ')]
                    if type_ == "":
                        type_ = None
                else:
                    type_ = class_name[:class_name.rindex(' ')]
                    
                class_name = class_name[class_name.rindex(' ') + 1:]
                
            method_name = class_name
            if '<' in method_name:
                method_name = method_name[:method_name.index('<')]
            if "::" in method_name:
                method_name = method_name[method_name.rindex("::") + 2:]
            
            if class_name.endswith(method_name):
                if "::" in class_name:
                    class_name = class_name[:class_name.rindex("::")]
                else:
                    class_name = None
            
            class_name_ = class_name[class_name.rindex("::") + 2:] if class_name and "::" in class_name else class_name
            if class_name_ == method_name:
                is_constructor = True

            if method_name.startswith('~'):
                is_destructor = True
        
        args: list[str] = []
        if args_str is not None:
            current_arg = []
            depth = 0
            for char in args_str:
                if char in '(<':
                    depth += 1
                elif char in ')>':
                    depth -= 1
                if char == ',' and depth == 0:
                    args.append(''.join(current_arg))
                    current_arg = []
                else:
                    current_arg.append(char)
            if current_arg:
                args.append(''.join(current_arg))
        
        args = [arg.strip() for arg in args]

        for i, arg in enumerate(args):
            for k, v in replace_class_map.items():
                arg = arg.replace(k, v)
            args[i] = arg
        
        if not is_template_class_member:
            lower_method_name = method_name.lower()
            if lower_method_name.startswith(("is", "has", "can", "should", "contains")) or \
               lower_method_name.endswith("exists") or \
               (lower_method_name.startswith("may") and not lower_method_name.startswith("maybe")):
                type_ = "bool"
            elif lower_method_name.startswith("get") and lower_method_name.endswith("count"):
                type_ = "int"
            
            if lower_method_name == "getinstance":
                type_ = class_name + '*'
            
            if lower_method_name == "getname" and args == []:
                comment = "NOTE: Arguments may be incorrect"
            
            if method_name in {"operator=", "operator<<", "operator>>", "operator<<=", "operator>>=", "operator+", 
                               "operator-", "operator*", "operator/", "operator%", "operator++", "operator--",
                               "operator+=", "operator-=", "operator*=", "operator/=", "operator%=", "operator&",
                               "operator|", "operator^", "operator&=", "operator|=", "operator^=", "operator~",
                               "operator[]", "operator()", "operator->", "operator->*"}:
                type_ = class_name + "&"
            elif method_name in {"operator==", "operator!=", "operator<", "operator>", "operator<=", "operator>=",
                                 "operator!", "operator&&", "operator||"}:
                type_ = "bool"
            elif method_name in {"operator new", "operator new[]"}:
                type_ = "void*"
            elif method_name in {"operator delete", "operator delete[]"}:
                type_ = "void"

        if class_name is not None and (class_name == specified_class_name or class_name.startswith(specified_class_name + "::")):
            if class_name not in classes:
                parent = None
                if (class_name.startswith("Clientbound") or class_name.startswith("Serverbound")) and class_name.endswith("Packet"):
                    parent = CppParentClassInfo("Packet", 0x10)
                size = class_size if class_name == specified_class_name else 0
                classes[class_name] = CppClass(class_name, parent=parent, class_size=size, code_style=code_style)
            
            class_or_namespace = classes[class_name]
            
            if is_template_class_member:
                template_class_full_name = f"{class_name}::{template_class_name}"
                
                if template_class_full_name not in class_or_namespace.template_classes:
                    template_class = CppTemplateClass(template_class_full_name)
                    class_or_namespace.add_template_class(template_class)
                else:
                    template_class = class_or_namespace.template_classes[template_class_full_name]
                
                if is_destructor:
                    method = CppMethod(
                        address,
                        name="__dt",
                        class_name=template_class_name,
                        comment_out=False,
                        type_="void",
                        default_return_type=default_return_type,
                        is_static=False,
                        is_constructor=False,
                        is_destructor=False,
                        inline=inline,
                        comment=comment,
                        args=["bool"],
                        code_style=code_style,
                        template_specialization=template_specialization
                    )
                    template_class.add_specialization(template_specialization, method)
            else:
                class_name_ = class_name[class_name.rindex("::") + 2:] if class_name and "::" in class_name else class_name
                
                special_method = None
                if is_constructor or is_destructor:
                    special_method = CppMethod(
                        address,
                        name="__ct" if is_constructor else "__dt",
                        class_name=class_name_,
                        comment_out=False,
                        type_=class_name + '*' if is_constructor else "void",
                        default_return_type=default_return_type,
                        is_static=is_constructor,
                        is_constructor=False,
                        is_destructor=False,
                        inline=inline,
                        comment=comment, 
                        args=([class_name_ + " *"] if is_constructor else []) + args + (["bool"] if is_destructor else []),
                        code_style=code_style,
                        template_specialization=template_specialization
                    )
                method = CppMethod(
                    address,
                    name=method_name,
                    class_name=class_name_,
                    comment_out=False,
                    type_=type_,
                    default_return_type=default_return_type,
                    is_static=is_static,
                    is_constructor=is_constructor,
                    is_destructor=is_destructor,
                    inline=inline,
                    comment=comment, 
                    args=args,
                    code_style=code_style,
                    template_specialization=template_specialization
                )
                
                if commentout_duplicated_method:
                    if any(
                        (
                            func.name == method_name and \
                            func.class_name == class_name_ and \
                            func.args == args and \
                            func.type_ == type_ and \
                            func.is_static == is_static and \
                            func.is_constructor == is_constructor and \
                            func.is_destructor == is_destructor and \
                            func.template_specialization == template_specialization
                        )
                        for func in classes[class_name].funcs
                    ):
                        method.comment_out = True
                
                if special_method:
                    classes[class_name].add_method(special_method)
                if not special_method or code_style != CodeStyle.New:
                    classes[class_name].add_method(method)

    for class_ in classes.values():
        if "::" in class_.name:
            outer_class_name = class_.name[:class_.name.rindex("::")]
            if outer_class_name in classes:
                classes[outer_class_name].add_inner_class(class_)

    result_parts = []
    for class_ in classes.values():
        if class_.name == specified_class_name:
            result_parts.append(class_.__str__())
        elif class_.name.startswith(specified_class_name + "::"):
            outer_class_name = class_.name[:class_.name.rindex("::")]
            if outer_class_name in classes:
                continue
            if outer_class_name == specified_class_name or not outer_class_name.startswith(specified_class_name):
                result_parts.append(class_.__str__())

    return '\n'.join(result_parts).strip()


def main(
    symbols_json: str,
    specified_class_name: str,
    commentout_duplicated_method: bool,
    inline: bool,
    class_size: int,
    default_return_type: ReturnType,
    code_style: CodeStyle
):
    result = parse(
        symbols_json=symbols_json,
        specified_class_name=specified_class_name,
        commentout_duplicated_method=commentout_duplicated_method,
        inline=inline,
        default_return_type=default_return_type,
        class_size=class_size,
        code_style=code_style
    )
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MC Class Analyzer")
    parser.add_argument("--symbol-file", type=str, help="Path to symbols.json")
    parser.add_argument("--class-name", type=str, help="Class name to generate")
    parser.add_argument("--commentout-duplicated-method", action="store_true", help="Comment out duplicated methods")
    parser.add_argument("--inline", action="store_true", help="Add inline keyword to methods")
    parser.add_argument("--class-size", type=int, default=0, help="Class size")
    parser.add_argument("--default-return-type", type=str, default=None, choices=[type_.value for type_ in ReturnType], help="Default return type")
    parser.add_argument("--code-style", type=str, default=CodeStyle.Basic.value, choices=[style.value for style in CodeStyle], help="Code style")

    args = parser.parse_args()

    if args.default_return_type is None:
        if args.code_style == CodeStyle.Basic.value:
            default_return_type = ReturnType.unsigned_int
        elif args.code_style == CodeStyle.New:
            default_return_type = ReturnType.uint32_t
        else:
            default_return_type = ReturnType.unsigned_int
    else:
        default_return_type = ReturnType(args.default_return_type)

    main(args.symbol_file, args.class_name, args.commentout_duplicated_method, args.inline, args.class_size, default_return_type, CodeStyle(args.code_style))
